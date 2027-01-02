"""Stress and regression unit tests for backend/app/extractor.py."""

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import ClassVar

import httpx
import pymupdf as fitz
import pytest
from pydantic import ValidationError

from app import extractor
from app.extractor import (
    _normalize_line_text,
    extract_text_column_safe,
    extract_uploaded_pdf,
    fetch_arxiv_paper,
    parse_arxiv_id,
    strip_references_and_appendices,
    validate_pdf_bytes,
)
from app.schemas import EdgeRelation, NodeType, PaperEdge, PaperNode


class TestParseArxivId:
    @pytest.mark.parametrize(
        ("raw_input", "expected"),
        [
            ("1706.03762", ("1706.03762", None)),
            ("1706.03762v7", ("1706.03762", "v7")),
            ("arXiv:1706.03762", ("1706.03762", None)),
            ("ARXIV:1706.03762v3", ("1706.03762", "v3")),
            ("hep-th/9901001v1", ("hep-th/9901001", "v1")),
            ("math.GT/0309136", ("math.GT/0309136", None)),
            ("https://arxiv.org/abs/1706.03762", ("1706.03762", None)),
            ("https://arxiv.org/pdf/1706.03762v2.pdf", ("1706.03762", "v2")),
            ("HTTPS://ARXIV.ORG/abs/1706.03762", ("1706.03762", None)),
            ("HTTP://WWW.ARXIV.ORG/pdf/1706.03762v1.pdf", ("1706.03762", "v1")),
            (
                "https://arxiv.org/abs/1706.03762?next=https://evil.com#sec1",
                ("1706.03762", None),
            ),
        ],
    )
    def test_valid_inputs(
        self, raw_input: str, expected: tuple[str, str | None]
    ) -> None:
        assert parse_arxiv_id(raw_input) == expected

    @pytest.mark.parametrize(
        "bad_input",
        [
            "",
            "   ",
            "1706.03762v0",
            "https://evil.com/abs/1706.03762",
            "https://evil.com/?id=https://arxiv.org/abs/1706.03762",
            "https://arxiv.org.evil.com/abs/1706.03762",
            "https://arxiv.org./abs/1706.03762",
            "https://\u0430rxiv.org/abs/1706.03762",
            "https://xn--rxiv-1ca.org/abs/1706.03762",
            "https://arxiv.org/abs/%2e%2e/1706.03762",
            "https://arxiv.org/abs/../1706.03762",
            "https://arxiv.org/pdf/1706.03762/../../etc/passwd",
            "http://127.0.0.1/abs/1706.03762",
            "http://[::1]/abs/1706.03762",
            "file:///etc/passwd",
            "http://localhost:8000/abs/1706.03762",
            "https://arxiv.org:8443/abs/1706.03762",
            "https://user@arxiv.org/abs/1706.03762",
            "https://arxiv.org/user/1706.03762",
            "1706.03762\x00evil",
            "1" * 300,
            "not-an-arxiv-id",
        ],
    )
    def test_rejects_ssrf_and_invalid_inputs(self, bad_input: str) -> None:
        with pytest.raises(ValueError):
            parse_arxiv_id(bad_input)


_REAL_HTTPX_CLIENT = httpx.Client


def _make_fake_arxiv_client(short_id: str = "1706.03762v7") -> type:
    """Create a deterministic fake arxiv.Client returning one metadata record."""

    class _FakeAuthor:
        def __init__(self, name: str) -> None:
            self.name = name

    class _FakeResult:
        title = "Attention Is\nAll You Need"
        summary = "We propose a new\nnetwork architecture."
        authors: ClassVar[list[_FakeAuthor]] = [
            _FakeAuthor("Ashish Vaswani"),
            _FakeAuthor("Noam Shazeer"),
        ]
        published = datetime(2017, 6, 12, tzinfo=UTC)

        @staticmethod
        def get_short_id() -> str:
            return short_id

    class _FakeClient:
        @staticmethod
        def results(_search: object) -> list[_FakeResult]:
            return [_FakeResult()]

    return _FakeClient


def _patch_httpx_transport(
    monkeypatch: pytest.MonkeyPatch,
    handler: object,
) -> None:
    """Replace httpx.Client in extractor with a MockTransport-backed instance."""
    transport = httpx.MockTransport(handler)

    def _client_factory(**kwargs: object) -> httpx.Client:
        return _REAL_HTTPX_CLIENT(transport=transport, **kwargs)

    monkeypatch.setattr(extractor.httpx, "Client", _client_factory)


class _ChunkedPdfStream(httpx.SyncByteStream):
    """Chunked stream without Content-Length to exercise mid-stream byte caps."""

    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks

    def __iter__(self) -> Iterator[bytes]:
        yield from self._chunks


class TestRedirectAndNetworkDefense:
    @pytest.mark.parametrize(
        "redirect_target",
        [
            "https://evil.com/payload.pdf",
            "http://arxiv.org/pdf/1706.03762.pdf",
            "https://arxiv.org:8443/pdf/1706.03762.pdf",
            "https://user@arxiv.org/pdf/1706.03762.pdf",
            "http://169.254.169.254/latest/meta-data",
        ],
    )
    def test_rejects_unsafe_httpx_redirects(
        self, monkeypatch: pytest.MonkeyPatch, redirect_target: str
    ) -> None:
        monkeypatch.setattr(extractor.arxiv, "Client", _make_fake_arxiv_client())

        def _handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": redirect_target})

        _patch_httpx_transport(monkeypatch, _handler)
        with pytest.raises(ValueError, match="Blocked unsafe"):
            fetch_arxiv_paper("1706.03762")

    def test_rejects_oversized_content_length_without_buffering(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(extractor, "MAX_UPLOAD_BYTES", 100)
        monkeypatch.setattr(extractor.arxiv, "Client", _make_fake_arxiv_client())

        def _handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"Content-Length": "500"},
                content=b"%PDF-1.4\n" + b"x" * 20,
            )

        _patch_httpx_transport(monkeypatch, _handler)
        with pytest.raises(ValueError, match="exceeds limit"):
            fetch_arxiv_paper("1706.03762")

    def test_rejects_streaming_payload_exceeding_cap(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(extractor, "MAX_UPLOAD_BYTES", 20)
        monkeypatch.setattr(extractor.arxiv, "Client", _make_fake_arxiv_client())

        def _handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                stream=_ChunkedPdfStream([b"%PDF-1.4\n", b"x" * 15, b"y" * 20]),
            )

        _patch_httpx_transport(monkeypatch, _handler)
        with pytest.raises(ValueError, match="exceeded limit"):
            fetch_arxiv_paper("1706.03762")

    def test_distinguishes_timeout_404_and_500_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(extractor.arxiv, "Client", _make_fake_arxiv_client())

        def _timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        _patch_httpx_transport(monkeypatch, _timeout_handler)
        with pytest.raises(TimeoutError, match="Timed out"):
            fetch_arxiv_paper("1706.03762")

        def _not_found_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(404)

        _patch_httpx_transport(monkeypatch, _not_found_handler)
        with pytest.raises(ValueError, match="not found"):
            fetch_arxiv_paper("1706.03762")

        def _server_err_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(503)

        _patch_httpx_transport(monkeypatch, _server_err_handler)
        with pytest.raises(RuntimeError, match="HTTP 503"):
            fetch_arxiv_paper("1706.03762")

    def test_rejects_malformed_arxiv_metadata(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class _BadClient:
            @staticmethod
            def results(_search: object) -> list[object]:
                return [SimpleNamespace(get_short_id=lambda: "not-valid")]

        monkeypatch.setattr(extractor.arxiv, "Client", _BadClient)
        with pytest.raises(ValueError, match="Malformed metadata"):
            fetch_arxiv_paper("1706.03762")


class TestValidatePdfBytes:
    def test_empty_bytes_raises(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            validate_pdf_bytes(b"")

    def test_missing_magic_header_raises(self) -> None:
        with pytest.raises(ValueError, match="%PDF-"):
            validate_pdf_bytes(b"<html>not a pdf</html>")

    def test_oversized_payload_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(extractor, "MAX_UPLOAD_BYTES", 10)
        with pytest.raises(ValueError, match="exceeds limit"):
            validate_pdf_bytes(b"%PDF-1.4\n123456")

    def test_minimal_valid_header_passes(self) -> None:
        validate_pdf_bytes(b"%PDF-1.4\n%minimal")


def _build_simple_paper_pdf() -> bytes:
    """Create a valid 1-page PDF for parity and smoke tests."""
    with fitz.open() as doc:
        page = doc.new_page(width=600, height=800)
        page.insert_textbox(
            fitz.Rect(40, 40, 560, 120),
            "PaperGraph: Grounded Graph Extraction",
            fontsize=14,
        )
        page.insert_textbox(
            fitz.Rect(40, 140, 560, 260),
            "1. Introduction\nWe extract structured concepts from PDFs.",
            fontsize=11,
        )
        return doc.tobytes()


class TestExtractTextColumnSafe:
    def test_blank_and_image_only_pdfs_raise(self) -> None:
        with fitz.open() as blank_doc:
            blank_doc.new_page(width=600, height=800)
            blank_bytes = blank_doc.tobytes()

        with pytest.raises(ValueError, match="no extractable text"):
            extract_text_column_safe(blank_bytes)

        with fitz.open() as img_doc:
            page = img_doc.new_page(width=600, height=800)
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 10, 10), False)
            page.insert_image(fitz.Rect(50, 50, 200, 200), pixmap=pix)
            img_bytes = img_doc.tobytes()

        with pytest.raises(ValueError, match="no extractable text"):
            extract_text_column_safe(img_bytes)

    def test_corrupted_truncated_pdf_raises(self) -> None:
        with pytest.raises(ValueError, match="Failed to parse"):
            extract_text_column_safe(b"%PDF-1.4\ncorrupted-truncated-stream")

    def test_encrypted_pdf_raises(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_text((50, 50), "Secret content")
            pdf_bytes = doc.tobytes(
                encryption=fitz.PDF_ENCRYPT_AES_256,
                owner_pw="owner123",
                user_pw="user123",
            )

        with pytest.raises(ValueError, match="encrypted"):
            extract_text_column_safe(pdf_bytes)

    def test_staggered_two_column_lines_across_gutter(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(330, 115, 560, 260),
                "RIGHT_L1\nRIGHT_L2\nRIGHT_L3",
                fontsize=11,
            )
            page.insert_textbox(
                fitz.Rect(40, 120, 270, 260),
                "LEFT_L1\nLEFT_L2\nLEFT_L3",
                fontsize=11,
            )
            pdf_bytes = doc.tobytes()

        extracted = extract_text_column_safe(pdf_bytes)
        assert extracted.index("LEFT_L1") < extracted.index("LEFT_L3")
        assert extracted.index("LEFT_L3") < extracted.index("RIGHT_L1")

    def test_mixed_full_width_and_two_column_bands(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(40, 40, 560, 90),
                "TITLE: Punctuation, Scaling Laws & Graphs (v2) - A Survey!",
                fontsize=13,
            )
            page.insert_textbox(
                fitz.Rect(330, 120, 560, 220),
                "TOP_RIGHT_COL",
                fontsize=11,
            )
            page.insert_textbox(
                fitz.Rect(40, 125, 270, 220),
                "TOP_LEFT_COL",
                fontsize=11,
            )
            page.insert_textbox(
                fitz.Rect(40, 260, 560, 320),
                "WIDE_TABLE: Model A | Dataset X | 95.4% Accuracy across runs",
                fontsize=11,
            )
            page.insert_textbox(
                fitz.Rect(330, 360, 560, 460),
                "BOT_RIGHT_COL",
                fontsize=11,
            )
            page.insert_textbox(
                fitz.Rect(40, 365, 270, 460),
                "BOT_LEFT_COL",
                fontsize=11,
            )
            pdf_bytes = doc.tobytes()

        extracted = extract_text_column_safe(pdf_bytes)
        order = [
            extracted.index("TITLE: Punctuation"),
            extracted.index("TOP_LEFT_COL"),
            extracted.index("TOP_RIGHT_COL"),
            extracted.index("WIDE_TABLE"),
            extracted.index("BOT_LEFT_COL"),
            extracted.index("BOT_RIGHT_COL"),
        ]
        assert order == sorted(order)

    def test_single_column_paper_preserves_top_to_bottom_order(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(50, 40, 250, 70),
                "1. Introduction",
                fontsize=12,
            )
            page.insert_textbox(
                fitz.Rect(50, 90, 550, 180),
                (
                    "SINGLE_COL_PARA_1: Full-width explanation spanning across "
                    "the entire single-column body text."
                ),
                fontsize=11,
            )
            page.insert_textbox(
                fitz.Rect(50, 200, 250, 230),
                "2. Methodology",
                fontsize=12,
            )
            page.insert_textbox(
                fitz.Rect(50, 250, 550, 340),
                (
                    "SINGLE_COL_PARA_2: Detailed algorithm description spanning "
                    "the entire single-column body text."
                ),
                fontsize=11,
            )
            pdf_bytes = doc.tobytes()

        extracted = extract_text_column_safe(pdf_bytes)
        order = [
            extracted.index("1. Introduction"),
            extracted.index("SINGLE_COL_PARA_1"),
            extracted.index("2. Methodology"),
            extracted.index("SINGLE_COL_PARA_2"),
        ]
        assert order == sorted(order)

    def test_multi_page_markers_and_order(self) -> None:
        with fitz.open() as doc:
            for idx in range(1, 4):
                page = doc.new_page(width=600, height=800)
                page.insert_textbox(
                    fitz.Rect(40, 60, 560, 140),
                    f"PAGE_{idx}_CONTENT: Body text for page {idx}.",
                    fontsize=11,
                )
            pdf_bytes = doc.tobytes()

        extracted = extract_text_column_safe(pdf_bytes)
        order = [
            extracted.index("[[PAGE 1]]"),
            extracted.index("PAGE_1_CONTENT"),
            extracted.index("[[PAGE 2]]"),
            extracted.index("PAGE_2_CONTENT"),
            extracted.index("[[PAGE 3]]"),
            extracted.index("PAGE_3_CONTENT"),
        ]
        assert order == sorted(order)

    def test_text_fidelity_and_centered_narrow_title(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(210, 40, 390, 80),
                "CENTERED_TITLE",
                fontsize=12,
                align=fitz.TEXT_ALIGN_CENTER,
            )
            page.insert_textbox(
                fitz.Rect(40, 120, 260, 260),
                "trans-\nformer self-\nattention a\u00a0b x -\ny",
                fontsize=11,
            )
            pdf_bytes = doc.tobytes()

        extracted = extract_text_column_safe(pdf_bytes)
        assert extracted.index("CENTERED_TITLE") < extracted.index("transformer")
        assert "transformer" in extracted
        assert "self-attention" in extracted
        assert "a b" in extracted
        assert "x -\ny" in extracted

        normalized = _normalize_line_text(
            "ef\ufb01cient \ufb02ow \ufb00 \ufb03 \ufb04\u00a0word\u200b\u00ad"
        )
        assert normalized == "efficient flow ff ffi ffl word"


class TestStripReferencesAndAppendices:
    @pytest.mark.parametrize(
        "heading",
        [
            "References",
            "References   \t  ",
            "REFERENCES:",
            "VII. REFERENCES",
            "7. Bibliography",
            "Appendix A",
            "Appendix A: Proofs",
        ],
    )
    def test_truncates_at_standalone_headings(self, heading: str) -> None:
        text = (
            "[[PAGE 1]]\n"
            "1. Introduction\n"
            "Our method builds on prior work.\n\n"
            "5. Conclusion\n"
            "We achieved strong results.\n\n"
            f"{heading}\n"
            "[1] Vaswani et al., 2017.\n"
        )
        stripped = strip_references_and_appendices(text)
        assert "5. Conclusion" in stripped
        assert "We achieved strong results." in stripped
        assert heading.strip() not in stripped
        assert "[1] Vaswani" not in stripped

    def test_preserves_limitations_conclusion_acknowledgments_and_inline(self) -> None:
        text = (
            "[[PAGE 1]]\n"
            "We compare against prior references in the literature.\n"
            "See Appendix A for hyperparameter details.\n\n"
            "6. Limitations\n"
            "Context window size remains bounded.\n\n"
            "7. Conclusion\n"
            "We conclude with open questions.\n\n"
            "Acknowledgments\n"
            "We thank the reviewers.\n"
        )
        stripped = strip_references_and_appendices(text)
        assert stripped == text

    def test_ignores_toc_lines_and_never_returns_empty_string(self) -> None:
        toc_text = (
            "[[PAGE 1]]\n"
            "Table of Contents\n"
            "References .......... 10\n"
            "7. Bibliography   15\n"
            "Appendix A: Proofs .......... 12\n\n"
            "1. Introduction\n"
            "Body text stays intact.\n"
        )
        assert strip_references_and_appendices(toc_text) == toc_text

        heading_only = "References\n[1] Vaswani et al., 2017.\n"
        assert strip_references_and_appendices(heading_only) == heading_only


class TestPayloadParityAndSchemas:
    def test_upload_and_arxiv_payload_key_parity_and_hash(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pdf_bytes = _build_simple_paper_pdf()
        expected_hash = hashlib.sha256(pdf_bytes).hexdigest()

        monkeypatch.setattr(
            extractor.arxiv, "Client", _make_fake_arxiv_client("1706.03762v7")
        )

        def _handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=pdf_bytes)

        _patch_httpx_transport(monkeypatch, _handler)

        arxiv_payload = fetch_arxiv_paper("https://arxiv.org/abs/1706.03762")
        upload_payload = extract_uploaded_pdf(pdf_bytes, "attention_paper.pdf")

        assert set(upload_payload.keys()) == set(arxiv_payload.keys())
        assert arxiv_payload["arxiv_id"] == "1706.03762"
        assert arxiv_payload["arxiv_version"] == "v7"
        assert arxiv_payload["content_hash"] == expected_hash
        assert upload_payload["arxiv_id"] == expected_hash[:12]
        assert upload_payload["arxiv_version"] == "upload"
        assert upload_payload["content_hash"] == expected_hash
        assert upload_payload["title"] == "PaperGraph: Grounded Graph Extraction"

    def test_upload_title_resolution_priority(self) -> None:
        # 1. Valid PDF metadata title wins over page-1 heading and filename
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(40, 40, 560, 100),
                "Heading Title On Page One",
                fontsize=16,
            )
            doc.set_metadata({"title": "Authoritative Metadata Title"})
            meta_pdf = doc.tobytes()
        assert (
            extract_uploaded_pdf(meta_pdf, "raw_file.pdf")["title"]
            == "Authoritative Metadata Title"
        )

        # 2. Generic metadata title falls back to largest page-1 heading
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(40, 40, 560, 100),
                "Real Extracted Heading Title",
                fontsize=18,
            )
            page.insert_textbox(
                fitz.Rect(40, 140, 560, 240),
                "Smaller body text paragraph underneath.",
                fontsize=10,
            )
            doc.set_metadata({"title": "Untitled"})
            heading_pdf = doc.tobytes()
        assert (
            extract_uploaded_pdf(heading_pdf, "raw_file.pdf")["title"]
            == "Real Extracted Heading Title"
        )

        # 3. Bare filename stem used when metadata & page-1 text are non-title noise
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(40, 40, 560, 100),
                "12345",
                fontsize=14,
            )
            doc.set_metadata({"title": "raw_file"})
            fallback_pdf = doc.tobytes()
        assert extract_uploaded_pdf(fallback_pdf, "raw_file.pdf")["title"] == "raw_file"

    def test_upload_title_ignores_chart_axis_labels_and_lower_page_text(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            # Real title in the top 35% (y=50 < 280) at 16pt
            page.insert_textbox(
                fitz.Rect(40, 50, 560, 120),
                "Deep Residual Learning for Image Recognition",
                fontsize=16,
            )
            # Chart axis label even in top 35% with %, iter., repeated tokens at 22pt
            page.insert_textbox(
                fitz.Rect(40, 180, 560, 240),
                "training error (%) test error (%) iter. (1e4)",
                fontsize=22,
            )
            # Huge heading in the lower half of page 1 (y=450 >= 280) must be ignored
            page.insert_textbox(
                fitz.Rect(40, 450, 560, 520),
                "Lower Half Figure Caption Heading",
                fontsize=26,
            )
            doc.set_metadata({"title": ""})
            pdf_bytes = doc.tobytes()

        assert (
            extract_uploaded_pdf(pdf_bytes, "a.pdf")["title"]
            == "Deep Residual Learning for Image Recognition"
        )

    def test_upload_title_groups_multiline_title_and_ignores_noise_headers(
        self,
    ) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            # Simulated arXiv header / watermark and page number noise
            page.insert_textbox(
                fitz.Rect(40, 20, 560, 48),
                "arXiv:1512.03385v1 [cs.CV] 10 Dec 2015",
                fontsize=18,
            )
            page.insert_textbox(
                fitz.Rect(520, 20, 580, 45),
                "1",
                fontsize=14,
            )
            # Two-line title where line 2 alone has only 2 alpha words
            page.insert_textbox(
                fitz.Rect(40, 90, 560, 150),
                "Deep Residual Learning for\nImage Recognition",
                fontsize=17,
            )
            # Figure/chart noise elsewhere on page 1
            page.insert_textbox(
                fitz.Rect(40, 190, 560, 240),
                "training error (%) test error (%) iter. (1e4)",
                fontsize=22,
            )
            page.insert_textbox(
                fitz.Rect(40, 260, 560, 300),
                "Figure 1: Residual learning building block diagram",
                fontsize=19,
            )
            doc.set_metadata({"title": "a"})
            pdf_bytes = doc.tobytes()

        assert (
            extract_uploaded_pdf(pdf_bytes, "a.pdf")["title"]
            == "Deep Residual Learning for Image Recognition"
        )

    def test_upload_extracts_standalone_and_inline_abstracts(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(40, 40, 560, 90),
                "Deep Residual Learning for Image Recognition",
                fontsize=16,
            )
            page.insert_textbox(
                fitz.Rect(40, 120, 560, 260),
                (
                    "Abstract\n"
                    "Deeper neural networks are more difficult to train. "
                    "We present a residual learning framework.\n\n"
                    "1. Introduction\n"
                    "Deep networks have led to breakthroughs in vision."
                ),
                fontsize=11,
            )
            doc.set_metadata({"title": ""})
            standalone_pdf = doc.tobytes()

        extracted = extract_uploaded_pdf(standalone_pdf, "resnet.pdf")
        assert extracted["abstract"].startswith("Deeper neural networks")
        assert "residual learning framework" in extracted["abstract"]
        assert "breakthroughs in vision" not in extracted["abstract"]

        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_textbox(
                fitz.Rect(40, 40, 560, 90),
                "Inline Abstract Example Paper Title",
                fontsize=16,
            )
            page.insert_textbox(
                fitz.Rect(40, 120, 560, 260),
                (
                    "Abstract: We study compact knowledge graph extraction.\n"
                    "Keywords: graphs, PDFs, extraction"
                ),
                fontsize=11,
            )
            doc.set_metadata({"title": ""})
            inline_pdf = doc.tobytes()

        inline_payload = extract_uploaded_pdf(inline_pdf, "inline.pdf")
        assert inline_payload["abstract"] == (
            "We study compact knowledge graph extraction."
        )

    def test_upload_without_abstract_heading_returns_empty_abstract(self) -> None:
        pdf_bytes = _build_simple_paper_pdf()
        payload = extract_uploaded_pdf(pdf_bytes, "no_abstract.pdf")
        assert payload["abstract"] == ""

    def test_flattened_print_to_pdf_low_text_density_raises(self) -> None:
        with fitz.open() as doc:
            for idx in range(5):
                page = doc.new_page(width=600, height=800)
                if idx == 0:
                    page.insert_textbox(
                        fitz.Rect(40, 40, 300, 100),
                        "training error (%) iter. (1e4)",
                        fontsize=8,
                    )
            flattened_bytes = doc.tobytes()

        with pytest.raises(ValueError, match="Print to PDF"):
            extract_text_column_safe(flattened_bytes)

    def test_schemas_enforce_page_number_and_non_empty_ids(self) -> None:
        with pytest.raises(ValidationError):
            PaperNode(
                id="",
                label="Attention",
                type=NodeType.METHODOLOGY,
                summary="Self-attention mechanism.",
            )

        with pytest.raises(ValidationError):
            PaperNode(
                id="self_attention",
                label="Attention",
                type=NodeType.METHODOLOGY,
                summary="Self-attention mechanism.",
                page_number=0,
            )

        edge = PaperEdge(
            source="self_attention",
            target="bleu",
            relation=EdgeRelation.EVALUATED_ON,
            label="measured by",
        )
        assert edge.source == "self_attention"
