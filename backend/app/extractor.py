"""Column-safe PDF text extraction and SSRF-safe arXiv retrieval."""

import hashlib
import re
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import urlparse

import arxiv
import httpx
import pymupdf as fitz

from app.config import HTTP_TIMEOUT_SECONDS, MAX_UPLOAD_BYTES, MAX_UPLOAD_MB

_PDF_MAGIC_HEADER = b"%PDF-"
_FULL_WIDTH_THRESHOLD = 0.6
_CENTER_SPAN_TOLERANCE = 10.0
_MAX_ARXIV_INPUT_LENGTH = 256
_ASCII_SPACE_ORD = 32
_HTTP_NOT_FOUND = 404
_ALLOWED_ARXIV_HOSTS = frozenset({"arxiv.org", "www.arxiv.org", "export.arxiv.org"})
_ALLOWED_URL_SCHEMES = frozenset({"http", "https"})
_ARXIV_PDF_URL_TEMPLATE = "https://arxiv.org/pdf/{paper_id}.pdf"
_DEFAULT_UPLOAD_TITLE = "Uploaded PDF"
_GENERIC_TITLE_VALUES = frozenset(
    {
        "untitled",
        "document",
        "paper",
        "latex",
        "microsoft word",
        "presentation",
        "slide",
        "report",
    }
)
_FILENAME_EXT_SUFFIXES = (".pdf", ".doc", ".docx", ".tex", ".txt", ".ppt", ".pptx")
_MIN_TITLE_LENGTH = 4
_MIN_TITLE_ALPHA_WORDS = 3
_MAX_TITLE_LENGTH = 200
_HEADING_FONT_TOLERANCE = 0.5
_TOP_PAGE_FRACTION = 0.42
_TITLE_LINE_GAP_FACTOR = 1.8
_HORIZONTAL_DIR_X_MIN = 0.9
_HORIZONTAL_DIR_Y_MAX = 0.1
_MIN_HEADING_LINE_HEIGHT = 10.0
_MIN_PAGES_FOR_DENSITY_CHECK = 4
_MIN_AVG_CHARS_PER_PAGE = 120
_MAX_ABSTRACT_LENGTH = 2500
_ABSTRACT_HEADING_RE = re.compile(
    r"^(?i:abstract)(?:\s*[:.\-\u2013\u2014]\s*(?P<inline>.+))?\s*$"
)
_ABSTRACT_END_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:(?:\d+(?:\.\d+)*\.?|[IVXLC]+\.?)\s+)?(?i:introduction|background|overview)"
    r"|(?i:keywords|key\s+words|index\s+terms|ccs\s+concepts)(?:\s*[:.\-\u2013\u2014].*)?"
    r"|\[\[PAGE\s+(?:[3-9]|\d{2,})\]\]"
    r")\s*$"
)
_PAGE_MARKER_LINE_RE = re.compile(r"^\[\[PAGE\s+\d+\]\]$")
_TITLE_NOISE_PREFIXES = (
    "http://",
    "https://",
    "arxiv:",
    "figure ",
    "fig. ",
    "table ",
    "page ",
    "proceedings of",
    "published as",
    "preprint",
)
_TITLE_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "by",
        "for",
        "from",
        "in",
        "of",
        "on",
        "the",
        "to",
        "via",
        "with",
    }
)
_NON_TITLE_MARKERS = ("%", "iter.")

_LIGATURE_TABLE = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "ft",
        "\ufb06": "st",
        "\u00a0": " ",
        "\u00ad": "",
        "\u200b": "",
        "\u200c": "",
        "\u200d": "",
        "\ufeff": "",
    }
)

_KEEP_HYPHEN_PREFIXES = frozenset(
    {
        "anti",
        "co",
        "cross",
        "end",
        "fine",
        "full",
        "high",
        "inter",
        "intra",
        "low",
        "multi",
        "non",
        "over",
        "post",
        "pre",
        "re",
        "real",
        "self",
        "semi",
        "state",
        "sub",
        "three",
        "two",
        "under",
        "well",
    }
)
_DEHYPHENATE_RE = re.compile(r"([A-Za-z]{2,})-\n([a-z]{2,})")

# Matches new-style (YYMM.NNNN[N]) and old-style (archive[.class]/YYMMNNN) IDs
_ARXIV_ID_RE = re.compile(
    r"^(?P<id>(?:\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Za-z]{2})?/\d{7}))"
    r"(?P<version>v[1-9]\d*)?$"
)

# Standalone section headings for stripping References, Bibliography, and Appendix
_SECTION_PREFIX = r"(?:(?:\d+(?:\.\d+)*\.?|[IVXLC]+\.?|[A-Z]\.)\s+)?"
_REFS_OR_BIB_HEADING_RE = re.compile(
    rf"^{_SECTION_PREFIX}(?i:references|bibliography):?\s*$"
)
_APPENDIX_HEADING_RE = re.compile(
    rf"^{_SECTION_PREFIX}(?i:appendi(?:x|ces))"
    r"(?:\s+(?:[A-Z](?:\.\d+)*|\d+(?:\.\d+)*))?(?:\s*[:.\-]\s+.*)?$"
)
_TOC_ENTRY_RE = re.compile(r"(?:\.{2,}|\s{2,})\s*\d+\s*$")


class PaperPayload(TypedDict):
    """Normalized extraction dictionary returned by paper ingestion helpers."""

    arxiv_id: str
    arxiv_version: str | None
    content_hash: str
    title: str
    authors: list[str]
    published: str
    abstract: str
    extracted_text: str


@dataclass(frozen=True)
class _TextBlock:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def x_center(self) -> float:
        return (self.x0 + self.x1) / 2.0


def parse_arxiv_id(raw_input: str) -> tuple[str, str | None]:
    """Extract canonical arXiv ID and version tag, rejecting non-arXiv URLs."""
    cleaned = raw_input.strip()
    if not cleaned:
        raise ValueError("arXiv input cannot be empty.")
    if len(cleaned) > _MAX_ARXIV_INPUT_LENGTH:
        raise ValueError("arXiv input exceeds maximum allowed length.")
    if any(ord(ch) < _ASCII_SPACE_ORD for ch in cleaned):
        raise ValueError("arXiv input contains invalid control characters.")

    candidate = cleaned
    lowered = cleaned.lower()

    if lowered.startswith("arxiv:"):
        candidate = cleaned[6:].strip()
    elif (
        "://" in cleaned
        or cleaned.startswith("//")
        or lowered.startswith(("arxiv.org/", "www.arxiv.org/", "export.arxiv.org/"))
    ):
        url_to_parse = cleaned if "://" in cleaned else f"https://{cleaned.lstrip('/')}"
        parsed = urlparse(url_to_parse)
        hostname = (parsed.hostname or "").lower()

        if (
            parsed.scheme.lower() not in _ALLOWED_URL_SCHEMES
            or hostname not in _ALLOWED_ARXIV_HOSTS
            or parsed.port is not None
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError(f"Rejected non-arXiv or unsafe URL: {raw_input!r}")

        path = parsed.path.strip("/")
        if path.startswith("abs/"):
            candidate = path[4:]
        elif path.startswith("pdf/"):
            candidate = path[4:]
            if candidate.lower().endswith(".pdf"):
                candidate = candidate[:-4]
        else:
            raise ValueError(f"Unsupported arXiv URL path: {raw_input!r}")

    match = _ARXIV_ID_RE.fullmatch(candidate)
    if not match:
        raise ValueError(f"Invalid arXiv identifier or URL: {raw_input!r}")

    return match.group("id"), match.group("version")


def validate_pdf_bytes(pdf_bytes: bytes) -> None:
    """Enforce upload size limits and verify the %PDF- magic header."""
    if not pdf_bytes:
        raise ValueError("PDF payload is empty.")
    if len(pdf_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError(
            f"PDF size ({len(pdf_bytes)} bytes) exceeds limit of {MAX_UPLOAD_MB} MB."
        )
    if not pdf_bytes.startswith(_PDF_MAGIC_HEADER):
        raise ValueError("Invalid file format: missing %PDF- magic header.")


def _is_spanning_block(block: _TextBlock, page_width: float) -> bool:
    """Return True if a block is full-width or straddles the page center gutter."""
    if page_width <= 0:
        return False
    if block.width > _FULL_WIDTH_THRESHOLD * page_width:
        return True
    midpoint = page_width / 2.0
    return (
        block.x0 < midpoint - _CENTER_SPAN_TOLERANCE
        and block.x1 > midpoint + _CENTER_SPAN_TOLERANCE
    )


def _sort_page_blocks(blocks: list[_TextBlock], page_width: float) -> list[_TextBlock]:
    """Order full-width blocks vertically with left-before-right narrow bands."""
    if not blocks:
        return []

    midpoint = page_width / 2.0
    full_width_blocks: list[_TextBlock] = []
    narrow_blocks: list[_TextBlock] = []

    for block in blocks:
        if _is_spanning_block(block, page_width):
            full_width_blocks.append(block)
        else:
            narrow_blocks.append(block)

    full_width_blocks.sort(key=lambda b: (b.y0, b.x0))

    def sort_narrow(items: list[_TextBlock]) -> list[_TextBlock]:
        return sorted(
            items,
            key=lambda b: (0 if b.x_center < midpoint else 1, b.y0, b.x0),
        )

    if not full_width_blocks:
        return sort_narrow(narrow_blocks)

    # Partition narrow blocks into vertical bands bounded by full-width blocks
    bands: list[list[_TextBlock]] = [[] for _ in range(len(full_width_blocks) + 1)]
    for block in narrow_blocks:
        band_index = sum(1 for fw in full_width_blocks if fw.y0 <= block.y0)
        bands[band_index].append(block)

    ordered: list[_TextBlock] = []
    for idx, fw_block in enumerate(full_width_blocks):
        ordered.extend(sort_narrow(bands[idx]))
        ordered.append(fw_block)
    ordered.extend(sort_narrow(bands[-1]))
    return ordered


def _normalize_line_text(text: str) -> str:
    """Normalize PDF ligatures, non-breaking spaces, and zero-width characters."""
    return text.translate(_LIGATURE_TABLE).strip()


def _dehyphenate_block_text(text: str) -> str:
    """Join soft-wrapped words across line breaks while preserving compounds/math."""

    def _replace(match: re.Match[str]) -> str:
        prefix, suffix = match.group(1), match.group(2)
        if prefix.lower() in _KEEP_HYPHEN_PREFIXES:
            return f"{prefix}-{suffix}"
        return f"{prefix}{suffix}"

    return _DEHYPHENATE_RE.sub(_replace, text)


def _line_text(line: dict[str, Any]) -> str:
    """Concatenate and normalize span texts within a PyMuPDF dict line."""
    raw = "".join(span.get("text", "") for span in line.get("spans", []))
    return _normalize_line_text(raw)


def _group_contiguous_lines(
    lines: list[tuple[float, float, float, float, str]],
) -> list[_TextBlock]:
    """Group vertically contiguous lines into _TextBlock instances."""
    if not lines:
        return []

    sorted_lines = sorted(lines, key=lambda item: (item[1], item[0]))
    blocks: list[_TextBlock] = []
    cur_x0, cur_y0, cur_x1, cur_y1, first_text = sorted_lines[0]
    cur_texts = [first_text]

    for lx0, ly0, lx1, ly1, text in sorted_lines[1:]:
        line_height = max(
            cur_y1 - cur_y0 if len(cur_texts) == 1 else (ly1 - ly0),
            10.0,
        )
        if ly0 - cur_y1 > 1.5 * line_height:
            blocks.append(
                _TextBlock(
                    cur_x0,
                    cur_y0,
                    cur_x1,
                    cur_y1,
                    _dehyphenate_block_text("\n".join(cur_texts)),
                )
            )
            cur_x0, cur_y0, cur_x1, cur_y1 = lx0, ly0, lx1, ly1
            cur_texts = [text]
        else:
            cur_x0 = min(cur_x0, lx0)
            cur_y0 = min(cur_y0, ly0)
            cur_x1 = max(cur_x1, lx1)
            cur_y1 = max(cur_y1, ly1)
            cur_texts.append(text)

    blocks.append(
        _TextBlock(
            cur_x0,
            cur_y0,
            cur_x1,
            cur_y1,
            _dehyphenate_block_text("\n".join(cur_texts)),
        )
    )
    return blocks


def _extract_page_text_blocks(page: fitz.Page) -> list[_TextBlock]:
    """Extract text blocks from a page, splitting blocks merged across gutters."""
    page_width = float(page.rect.width)
    midpoint = page_width / 2.0
    width_cutoff = _FULL_WIDTH_THRESHOLD * page_width
    text_blocks: list[_TextBlock] = []

    for raw_block in page.get_text("dict").get("blocks", []):
        if raw_block.get("type") != 0:
            continue

        parsed_lines: list[tuple[float, float, float, float, str]] = []
        for line in raw_block.get("lines", []):
            text = _line_text(line)
            if not text:
                continue
            lx0, ly0, lx1, ly1 = (float(v) for v in line["bbox"])
            parsed_lines.append((lx0, ly0, lx1, ly1, text))

        if not parsed_lines:
            continue

        bx0, by0, bx1, by1 = (float(v) for v in raw_block["bbox"])
        block_width = bx1 - bx0
        crosses_midpoint = any(
            lx0 < midpoint < lx1 for lx0, _, lx1, _, _ in parsed_lines
        )

        # If PyMuPDF merged left/right column lines into a wide block without any line
        # spanning the center gutter, split lines by column side before sorting.
        if page_width > 0 and block_width > width_cutoff and not crosses_midpoint:
            left_lines = [ln for ln in parsed_lines if (ln[0] + ln[2]) / 2.0 < midpoint]
            right_lines = [
                ln for ln in parsed_lines if (ln[0] + ln[2]) / 2.0 >= midpoint
            ]
            if left_lines and right_lines:
                text_blocks.extend(_group_contiguous_lines(left_lines))
                text_blocks.extend(_group_contiguous_lines(right_lines))
                continue

        joined = _dehyphenate_block_text("\n".join(item[4] for item in parsed_lines))
        text_blocks.append(_TextBlock(x0=bx0, y0=by0, x1=bx1, y1=by1, text=joined))

    return text_blocks


def extract_text_column_safe(pdf_bytes: bytes) -> str:
    """Extract text in memory with column-safe sorting and [[PAGE N]] markers."""
    validate_pdf_bytes(pdf_bytes)

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError("Failed to parse corrupted or invalid PDF document.") from exc

    with doc:
        if doc.is_encrypted:
            raise ValueError(
                "PDF is password-protected or encrypted and cannot be extracted."
            )
        if doc.page_count == 0:
            raise ValueError("PDF document contains no pages.")

        page_chunks: list[str] = []
        has_extractable_text = False
        total_body_chars = 0
        page_count = doc.page_count
        try:
            for page_index, page in enumerate(doc, start=1):
                text_blocks = _extract_page_text_blocks(page)
                ordered_blocks = _sort_page_blocks(text_blocks, float(page.rect.width))
                body = "\n\n".join(block.text for block in ordered_blocks)
                if body:
                    has_extractable_text = True
                    total_body_chars += len(body)
                    page_chunks.append(f"[[PAGE {page_index}]]\n{body}")
                else:
                    page_chunks.append(f"[[PAGE {page_index}]]")
        except Exception as exc:
            raise ValueError(
                "Failed to extract text from corrupted PDF document."
            ) from exc

    if not has_extractable_text:
        raise ValueError(
            "PDF contains no extractable text (it may be scanned or image-only)."
        )

    if (
        page_count >= _MIN_PAGES_FOR_DENSITY_CHECK
        and (total_body_chars / page_count) < _MIN_AVG_CHARS_PER_PAGE
    ):
        raise ValueError(
            "PDF contains almost no selectable text (likely scanned, image-only, "
            "or flattened via 'Print to PDF'). Download the original PDF instead, "
            "or enter its arXiv ID/URL."
        )

    return "\n\n".join(page_chunks)


def strip_references_and_appendices(text: str) -> str:
    """Truncate text at standalone References, Bibliography, or Appendix headings."""
    if not text:
        return ""

    lines = text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or _TOC_ENTRY_RE.search(stripped):
            continue
        if _REFS_OR_BIB_HEADING_RE.match(stripped) or _APPENDIX_HEADING_RE.match(
            stripped
        ):
            truncated = "\n".join(lines[:idx]).rstrip()
            return truncated if truncated.strip() else text

    return text


def _extract_and_hash_pdf(pdf_bytes: bytes) -> tuple[str, str]:
    """Validate PDF bytes, compute SHA-256 hash, and extract stripped body text."""
    validate_pdf_bytes(pdf_bytes)
    content_hash = hashlib.sha256(pdf_bytes).hexdigest()
    raw_text = extract_text_column_safe(pdf_bytes)
    extracted_text = strip_references_and_appendices(raw_text)
    return content_hash, extracted_text


def _validate_arxiv_http_url(url: httpx.URL) -> None:
    """Ensure every arXiv HTTP request or redirect stays on HTTPS arxiv.org."""
    host = (url.host or "").lower()
    is_arxiv_host = host == "arxiv.org" or host.endswith(".arxiv.org")
    if (
        url.scheme.lower() != "https"
        or not is_arxiv_host
        or url.port is not None
        or url.username
        or url.password
    ):
        raise ValueError(
            f"Blocked unsafe or non-arXiv redirect target: {url.scheme}://{host}"
        )


def _validate_request_hook(request: httpx.Request) -> None:
    """Validate each outgoing httpx request hop before sending."""
    _validate_arxiv_http_url(request.url)


def _download_arxiv_pdf(pdf_url: str, versioned_id: str) -> bytes:
    """Stream arXiv PDF bytes over HTTPS with redirect validation and size caps."""
    try:
        with (
            httpx.Client(
                timeout=HTTP_TIMEOUT_SECONDS,
                follow_redirects=True,
                event_hooks={"request": [_validate_request_hook]},
            ) as http_client,
            http_client.stream("GET", pdf_url) as response,
        ):
            _validate_arxiv_http_url(response.url)
            response.raise_for_status()

            content_length = response.headers.get("content-length")
            if content_length is not None and content_length.strip().isdigit():
                declared_size = int(content_length.strip())
                if declared_size > MAX_UPLOAD_BYTES:
                    raise ValueError(
                        f"arXiv PDF size ({declared_size} bytes) exceeds limit "
                        f"of {MAX_UPLOAD_MB} MB."
                    )

            buffer = bytearray()
            for chunk in response.iter_bytes():
                buffer.extend(chunk)
                if len(buffer) > MAX_UPLOAD_BYTES:
                    raise ValueError(
                        f"arXiv PDF download exceeded limit of {MAX_UPLOAD_MB} MB."
                    )
            return bytes(buffer)
    except httpx.TimeoutException as exc:
        raise TimeoutError(
            f"Timed out downloading arXiv PDF for {versioned_id} "
            f"after {HTTP_TIMEOUT_SECONDS}s."
        ) from exc
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        if status_code == _HTTP_NOT_FOUND:
            raise ValueError(
                f"arXiv PDF not found for identifier: {versioned_id}"
            ) from exc
        raise RuntimeError(
            f"arXiv PDF download failed with HTTP {status_code}."
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(
            f"Network error downloading arXiv PDF for {versioned_id}."
        ) from exc


def fetch_arxiv_paper(raw_input: str) -> PaperPayload:
    """Validate arXiv ID/URL, fetch metadata and PDF server-side, and extract text."""
    canonical_id, requested_version = parse_arxiv_id(raw_input)
    versioned_id = (
        f"{canonical_id}{requested_version}" if requested_version else canonical_id
    )
    pdf_url = _ARXIV_PDF_URL_TEMPLATE.format(paper_id=versioned_id)

    try:
        client = arxiv.Client()
        search = arxiv.Search(id_list=[versioned_id], max_results=1)
        results = list(client.results(search))
    except Exception as exc:
        raise RuntimeError(
            f"Failed to fetch arXiv metadata for {versioned_id}."
        ) from exc

    if not results:
        raise ValueError(f"No arXiv paper found for identifier: {versioned_id}")

    paper = results[0]
    try:
        short_id = paper.get_short_id()
        _, resolved_version = parse_arxiv_id(short_id)
        title = " ".join(str(paper.title).split())
        abstract = " ".join(str(paper.summary).split())
        authors = [str(author.name) for author in paper.authors]
        published = paper.published.strftime("%Y-%m-%d") if paper.published else ""
    except Exception as exc:
        raise ValueError(
            f"Malformed metadata returned by arXiv API for {versioned_id}."
        ) from exc

    arxiv_version = requested_version or resolved_version
    pdf_bytes = _download_arxiv_pdf(pdf_url, versioned_id)
    content_hash, extracted_text = _extract_and_hash_pdf(pdf_bytes)

    return {
        "arxiv_id": canonical_id,
        "arxiv_version": arxiv_version,
        "content_hash": content_hash,
        "title": title,
        "authors": authors,
        "published": published,
        "abstract": abstract,
        "extracted_text": extracted_text,
    }


def _has_repeated_content_tokens(cleaned: str) -> bool:
    """Return True if a non-stopword token repeats (typical of axis/chart labels)."""
    seen: set[str] = set()
    for raw_token in cleaned.lower().split():
        token = raw_token.strip(".,;:!?()[]{}'\"")
        if (
            not token
            or token in _TITLE_STOPWORDS
            or not any(ch.isalpha() for ch in token)
        ):
            continue
        if token in seen:
            return True
        seen.add(token)
    return False


def _is_noise_heading_line(cleaned: str, filename_stem: str) -> bool:
    """Return True if a single page-1 line is obvious noise rather than title text."""
    if len(cleaned) < 2:  # noqa: PLR2004
        return True
    lowered = cleaned.lower()
    return bool(
        lowered in _GENERIC_TITLE_VALUES
        or lowered.endswith(_FILENAME_EXT_SUFFIXES)
        or (filename_stem and lowered == filename_stem.lower())
        or any(marker in lowered for marker in _NON_TITLE_MARKERS)
        or lowered.startswith(_TITLE_NOISE_PREFIXES)
        or not any(ch.isalpha() for ch in cleaned)
    )


def _is_valid_title_candidate(candidate: str, filename_stem: str) -> bool:
    """Return True if candidate looks like a real document title rather than noise."""
    cleaned = " ".join(candidate.split())
    lowered = cleaned.lower()
    alpha_words = re.findall(r"[A-Za-z]{2,}", cleaned)
    return bool(
        len(cleaned) >= _MIN_TITLE_LENGTH
        and lowered not in _GENERIC_TITLE_VALUES
        and not lowered.endswith(_FILENAME_EXT_SUFFIXES)
        and not (filename_stem and lowered == filename_stem.lower())
        and not any(marker in lowered for marker in _NON_TITLE_MARKERS)
        and not lowered.startswith(_TITLE_NOISE_PREFIXES)
        and len(alpha_words) >= _MIN_TITLE_ALPHA_WORDS
        and not _has_repeated_content_tokens(cleaned)
    )


def _is_horizontal_line(line: dict[str, Any]) -> bool:
    """Return True for standard left-to-right horizontal PDF lines."""
    direction = line.get("dir")
    if not direction or len(direction) < 2:  # noqa: PLR2004
        return True
    dx, dy = float(direction[0]), float(direction[1])
    return dx >= _HORIZONTAL_DIR_X_MIN and abs(dy) <= _HORIZONTAL_DIR_Y_MAX


def _collect_top_heading_lines(
    page: fitz.Page,
    filename_stem: str,
) -> list[tuple[float, float, float, float, str]]:
    """Collect horizontal non-noise lines from the top 42% of page 1."""
    page_height = float(page.rect.height)
    top_cutoff = page_height * _TOP_PAGE_FRACTION if page_height > 0 else float("inf")
    spans_info: list[tuple[float, float, float, float, str]] = []

    for raw_block in page.get_text("dict").get("blocks", []):
        if raw_block.get("type") != 0:
            continue
        for line in raw_block.get("lines", []):
            if not _is_horizontal_line(line):
                continue
            lx0, ly0, _lx1, ly1 = (float(v) for v in line["bbox"])
            if ly0 >= top_cutoff:
                continue
            line_spans = line.get("spans", [])
            if not line_spans:
                continue
            text = _normalize_line_text(
                "".join(span.get("text", "") for span in line_spans)
            )
            if _is_noise_heading_line(text, filename_stem):
                continue
            max_size = max(float(span.get("size", 0.0)) for span in line_spans)
            if max_size > 0:
                spans_info.append((ly0, ly1, lx0, max_size, text))

    return spans_info


def _group_heading_lines(
    spans_info: list[tuple[float, float, float, float, str]],
) -> list[tuple[float, float, list[str]]]:
    """Group adjacent same-size lines so multi-line titles stay intact."""
    ordered = sorted(spans_info, key=lambda item: (item[0], item[2]))
    groups: list[tuple[float, float, list[str]]] = []

    first_y0, first_y1, _first_x0, first_size, first_text = ordered[0]
    cur_start_y0, cur_last_y0, cur_last_y1 = first_y0, first_y0, first_y1
    cur_size = first_size
    cur_texts = [first_text]

    for ly0, ly1, _lx0, size, text in ordered[1:]:
        line_height = max(cur_last_y1 - cur_last_y0, _MIN_HEADING_LINE_HEIGHT)
        same_size = abs(size - cur_size) <= _HEADING_FONT_TOLERANCE
        close_vertically = ly0 - cur_last_y1 <= _TITLE_LINE_GAP_FACTOR * line_height
        if same_size and close_vertically:
            cur_texts.append(text)
            cur_last_y0 = ly0
            cur_last_y1 = max(cur_last_y1, ly1)
            cur_size = max(cur_size, size)
        else:
            groups.append((cur_size, cur_start_y0, cur_texts))
            cur_start_y0, cur_last_y0, cur_last_y1 = ly0, ly0, ly1
            cur_size = size
            cur_texts = [text]

    groups.append((cur_size, cur_start_y0, cur_texts))
    return groups


def _extract_first_page_heading(page: fitz.Page, filename_stem: str) -> str:
    """Pick the largest valid heading line group from the top 42% of page 1."""
    spans_info = _collect_top_heading_lines(page, filename_stem)
    if not spans_info:
        return ""

    valid_groups = [
        (size, start_y0, joined)
        for size, start_y0, texts in _group_heading_lines(spans_info)
        if _is_valid_title_candidate(joined := " ".join(texts).strip(), filename_stem)
    ]
    if not valid_groups:
        return ""

    # Prefer largest font size, breaking ties by earliest vertical position
    best_group = max(valid_groups, key=lambda item: (item[0], -item[1]))
    return best_group[2][:_MAX_TITLE_LENGTH].strip()


def _extract_pdf_title(pdf_bytes: bytes, filename: str) -> str:
    """Resolve upload title: metadata title, page-1 heading, then filename stem."""
    stem = Path(filename).stem.strip() if filename else ""
    with suppress(Exception), fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        meta_title = " ".join(str((doc.metadata or {}).get("title") or "").split())
        if _is_valid_title_candidate(meta_title, stem):
            return meta_title[:_MAX_TITLE_LENGTH].strip()

        if doc.page_count > 0:
            heading_title = _extract_first_page_heading(doc[0], stem)
            if heading_title:
                return heading_title

    return stem or _DEFAULT_UPLOAD_TITLE


def _extract_pdf_abstract(extracted_text: str) -> str:
    """Extract the abstract paragraph from early pages of extracted PDF text."""
    lines = extracted_text.splitlines()
    capturing = False
    collected: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if not capturing:
            if re.match(r"^\[\[PAGE\s+(?:[3-9]|\d{2,})\]\]$", stripped):
                break
            match = _ABSTRACT_HEADING_RE.match(stripped)
            if match:
                capturing = True
                inline_text = (match.group("inline") or "").strip()
                if inline_text:
                    collected.append(inline_text)
            continue

        if _ABSTRACT_END_HEADING_RE.match(stripped):
            break
        if _PAGE_MARKER_LINE_RE.match(stripped):
            continue
        collected.append(stripped)
        if sum(len(part) for part in collected) >= _MAX_ABSTRACT_LENGTH:
            break

    abstract = " ".join(collected).strip()
    return abstract[:_MAX_ABSTRACT_LENGTH].strip()


def extract_uploaded_pdf(pdf_bytes: bytes, filename: str) -> PaperPayload:
    """Validate uploaded PDF bytes, hash contents, and extract column-safe text."""
    content_hash, extracted_text = _extract_and_hash_pdf(pdf_bytes)
    title = _extract_pdf_title(pdf_bytes, filename)
    abstract = _extract_pdf_abstract(extracted_text)

    return {
        "arxiv_id": content_hash[:12],
        "arxiv_version": "upload",
        "content_hash": content_hash,
        "title": title,
        "authors": [],
        "published": "",
        "abstract": abstract,
        "extracted_text": extracted_text,
    }
