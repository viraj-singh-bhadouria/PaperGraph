"""Column-safe PDF text extraction and SSRF-safe arXiv retrieval."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from urllib.parse import urlparse

import arxiv
import httpx
import pymupdf as fitz

from app.config import HTTP_TIMEOUT_SECONDS, MAX_UPLOAD_BYTES, MAX_UPLOAD_MB

_PDF_MAGIC_HEADER = b"%PDF-"
_FULL_WIDTH_THRESHOLD = 0.6
_ALLOWED_ARXIV_HOSTS = frozenset({"arxiv.org", "www.arxiv.org", "export.arxiv.org"})
_ALLOWED_URL_SCHEMES = frozenset({"http", "https"})
_ARXIV_PDF_URL_TEMPLATE = "https://arxiv.org/pdf/{paper_id}.pdf"
_DEFAULT_UPLOAD_TITLE = "Uploaded PDF"

# Matches new-style (YYMM.NNNN[N]) and old-style (archive[.class]/YYMMNNN) IDs with optional vN
_ARXIV_ID_RE = re.compile(
    r"^(?P<id>(?:\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Za-z]{2})?/\d{7}))(?P<version>v\d+)?$"
)

# Standalone section-heading patterns for stripping References, Bibliography, and Appendix
_SECTION_PREFIX = r"(?:(?:\d+(?:\.\d+)*\.?|[IVXLC]+\.?|[A-Z]\.)\s+)?"
_REFS_OR_BIB_HEADING_RE = re.compile(
    rf"^{_SECTION_PREFIX}(?i:references|bibliography)\s*$"
)
_APPENDIX_HEADING_RE = re.compile(
    rf"^{_SECTION_PREFIX}(?i:appendi(?:x|ces))(?:\s+(?:[A-Z](?:\.\d+)*|\d+(?:\.\d+)*))?(?:\s*[:.\-]\s+.*)?$"
)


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
    """Extract canonical arXiv ID and optional version tag, rejecting non-arXiv URLs."""
    cleaned = raw_input.strip()
    if not cleaned:
        raise ValueError("arXiv input cannot be empty.")

    candidate = cleaned
    lowered = cleaned.lower()

    if lowered.startswith("arxiv:"):
        candidate = cleaned[6:].strip()
    elif "://" in cleaned or cleaned.startswith("//") or lowered.startswith(
        ("arxiv.org/", "www.arxiv.org/", "export.arxiv.org/")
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


def _sort_page_blocks(blocks: list[_TextBlock], page_width: float) -> list[_TextBlock]:
    """Order full-width blocks vertically and sort narrow blocks left-before-right between them."""
    if not blocks:
        return []

    midpoint = page_width / 2.0
    width_cutoff = _FULL_WIDTH_THRESHOLD * page_width
    full_width_blocks: list[_TextBlock] = []
    narrow_blocks: list[_TextBlock] = []

    for block in blocks:
        if page_width > 0 and block.width > width_cutoff:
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


def _line_text(line: dict) -> str:
    """Concatenate span texts within a PyMuPDF dict line."""
    return "".join(span.get("text", "") for span in line.get("spans", [])).strip()


def _group_contiguous_lines(lines: list[tuple[float, float, float, float, str]]) -> list[_TextBlock]:
    """Group vertically contiguous lines into _TextBlock instances."""
    if not lines:
        return []

    sorted_lines = sorted(lines, key=lambda item: (item[1], item[0]))
    blocks: list[_TextBlock] = []
    cur_x0, cur_y0, cur_x1, cur_y1, first_text = sorted_lines[0]
    cur_texts = [first_text]

    for lx0, ly0, lx1, ly1, text in sorted_lines[1:]:
        line_height = max(cur_y1 - cur_y0 if len(cur_texts) == 1 else (ly1 - ly0), 10.0)
        if ly0 - cur_y1 > 1.5 * line_height:
            blocks.append(_TextBlock(cur_x0, cur_y0, cur_x1, cur_y1, "\n".join(cur_texts)))
            cur_x0, cur_y0, cur_x1, cur_y1 = lx0, ly0, lx1, ly1
            cur_texts = [text]
        else:
            cur_x0 = min(cur_x0, lx0)
            cur_y0 = min(cur_y0, ly0)
            cur_x1 = max(cur_x1, lx1)
            cur_y1 = max(cur_y1, ly1)
            cur_texts.append(text)

    blocks.append(_TextBlock(cur_x0, cur_y0, cur_x1, cur_y1, "\n".join(cur_texts)))
    return blocks


def _extract_page_text_blocks(page: fitz.Page) -> list[_TextBlock]:
    """Extract text blocks from a page, splitting blocks merged across column gutters."""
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
        crosses_midpoint = any(lx0 < midpoint < lx1 for lx0, _, lx1, _, _ in parsed_lines)

        # If PyMuPDF merged left/right column lines into a wide block without any line
        # spanning the center gutter, split lines by column side before sorting.
        if page_width > 0 and block_width > width_cutoff and not crosses_midpoint:
            left_lines = [ln for ln in parsed_lines if (ln[0] + ln[2]) / 2.0 < midpoint]
            right_lines = [ln for ln in parsed_lines if (ln[0] + ln[2]) / 2.0 >= midpoint]
            if left_lines and right_lines:
                text_blocks.extend(_group_contiguous_lines(left_lines))
                text_blocks.extend(_group_contiguous_lines(right_lines))
                continue

        joined = "\n".join(item[4] for item in parsed_lines)
        text_blocks.append(_TextBlock(x0=bx0, y0=by0, x1=bx1, y1=by1, text=joined))

    return text_blocks


def extract_text_column_safe(pdf_bytes: bytes) -> str:
    """Extract text in memory with full-width-aware column sorting and [[PAGE N]] markers."""
    validate_pdf_bytes(pdf_bytes)

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Failed to parse PDF document: {exc}") from exc

    with doc:
        if doc.page_count == 0:
            raise ValueError("PDF document contains no pages.")

        page_chunks: list[str] = []
        for page_index, page in enumerate(doc, start=1):
            text_blocks = _extract_page_text_blocks(page)
            ordered_blocks = _sort_page_blocks(text_blocks, float(page.rect.width))
            body = "\n\n".join(block.text for block in ordered_blocks)
            if body:
                page_chunks.append(f"[[PAGE {page_index}]]\n{body}")
            else:
                page_chunks.append(f"[[PAGE {page_index}]]")

    return "\n\n".join(page_chunks)


def strip_references_and_appendices(text: str) -> str:
    """Truncate text at standalone References, Bibliography, or Appendix headings."""
    if not text:
        return ""

    lines = text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if _REFS_OR_BIB_HEADING_RE.match(stripped) or _APPENDIX_HEADING_RE.match(stripped):
            return "\n".join(lines[:idx]).rstrip()

    return text


def _build_paper_payload(
    *,
    arxiv_id: str,
    arxiv_version: str | None,
    content_hash: str,
    title: str,
    authors: list[str],
    published: str,
    abstract: str,
    extracted_text: str,
) -> dict:
    """Construct the normalized extraction dictionary shared across ingestion paths."""
    return {
        "arxiv_id": arxiv_id,
        "arxiv_version": arxiv_version,
        "content_hash": content_hash,
        "title": title,
        "authors": authors,
        "published": published,
        "abstract": abstract,
        "extracted_text": extracted_text,
    }


def fetch_arxiv_paper(raw_input: str) -> dict:
    """Validate an arXiv ID/URL, fetch metadata and PDF server-side, and extract text."""
    canonical_id, requested_version = parse_arxiv_id(raw_input)
    versioned_id = f"{canonical_id}{requested_version}" if requested_version else canonical_id
    pdf_url = _ARXIV_PDF_URL_TEMPLATE.format(paper_id=versioned_id)

    client = arxiv.Client()
    search = arxiv.Search(id_list=[versioned_id], max_results=1)
    results = list(client.results(search))
    if not results:
        raise ValueError(f"No arXiv paper found for identifier: {versioned_id}")

    paper = results[0]
    _, resolved_version = parse_arxiv_id(paper.get_short_id())
    arxiv_version = requested_version or resolved_version

    with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=True) as http_client:
        response = http_client.get(pdf_url)
        response.raise_for_status()
        pdf_bytes = response.content

    validate_pdf_bytes(pdf_bytes)
    content_hash = hashlib.sha256(pdf_bytes).hexdigest()
    raw_text = extract_text_column_safe(pdf_bytes)
    extracted_text = strip_references_and_appendices(raw_text)

    title = " ".join(paper.title.split())
    abstract = " ".join(paper.summary.split())
    authors = [author.name for author in paper.authors]
    published = paper.published.strftime("%Y-%m-%d") if paper.published else ""

    return _build_paper_payload(
        arxiv_id=canonical_id,
        arxiv_version=arxiv_version,
        content_hash=content_hash,
        title=title,
        authors=authors,
        published=published,
        abstract=abstract,
        extracted_text=extracted_text,
    )


def extract_uploaded_pdf(pdf_bytes: bytes, filename: str) -> dict:
    """Validate uploaded PDF bytes, hash contents, and extract column-safe text."""
    validate_pdf_bytes(pdf_bytes)
    content_hash = hashlib.sha256(pdf_bytes).hexdigest()
    raw_text = extract_text_column_safe(pdf_bytes)
    extracted_text = strip_references_and_appendices(raw_text)

    stem = Path(filename).stem.strip() if filename else ""
    title = stem or _DEFAULT_UPLOAD_TITLE

    return _build_paper_payload(
        arxiv_id=content_hash[:12],
        arxiv_version="upload",
        content_hash=content_hash,
        title=title,
        authors=[],
        published="",
        abstract="",
        extracted_text=extracted_text,
    )
