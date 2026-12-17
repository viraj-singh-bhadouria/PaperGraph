"""Unit tests for backend/app/extractor.py."""

import httpx
import pymupdf as fitz
import pytest
from pydantic import ValidationError

from app import config, extractor
from app.extractor import (
    _normalize_line_text,
    _validate_arxiv_http_url,
    extract_text_column_safe,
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
            ("hep-th/9901001v1", ("hep-th/9901001", "v1")),
            ("math.GT/0309136", ("math.GT/0309136", None)),
            ("https://arxiv.org/abs/1706.03762", ("1706.03762", None)),
            ("https://arxiv.org/pdf/1706.03762v2.pdf", ("1706.03762", "v2")),
            ("HTTPS://ARXIV.ORG/abs/1706.03762", ("1706.03762", None)),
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
            "https://arxiv.org.evil.com/abs/1706.03762",
            "https://arxiv.org./abs/1706.03762",
            "https://\u0430rxiv.org/abs/1706.03762",
            "https://arxiv.org/abs/%2e%2e/1706.03762",
            "https://arxiv.org/abs/../1706.03762",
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


class TestRedirectUrlValidation:
    @pytest.mark.parametrize(
        "safe_url",
        [
            "https://arxiv.org/pdf/1706.03762.pdf",
            "https://export.arxiv.org/pdf/1706.03762.pdf",
        ],
    )
    def test_allows_https_arxiv_urls(self, safe_url: str) -> None:
        _validate_arxiv_http_url(httpx.URL(safe_url))

    @pytest.mark.parametrize(
        "unsafe_url",
        [
            "http://arxiv.org/pdf/1706.03762.pdf",
            "https://evil.com/payload.pdf",
            "https://arxiv.org:8443/pdf/1706.03762.pdf",
            "https://user@arxiv.org/pdf/1706.03762.pdf",
            "http://169.254.169.254/latest/meta-data",
        ],
    )
    def test_blocks_unsafe_redirect_targets(self, unsafe_url: str) -> None:
        with pytest.raises(ValueError, match="Blocked unsafe"):
            _validate_arxiv_http_url(httpx.URL(unsafe_url))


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


def _build_two_column_test_pdf() -> bytes:
    """Create a 2-page PDF with a full-width title and two columns on page 1."""
    with fitz.open() as doc:
        page1 = doc.new_page(width=600, height=800)
        # Full-width title spanning > 60% of the 600pt page width
        page1.insert_textbox(
            fitz.Rect(40, 40, 560, 100),
            (
                "FULL_WIDTH_TITLE: Column-Safe Knowledge Graph Extraction "
                "Across Academic Layouts"
            ),
            fontsize=14,
        )
        # Insert right-column before left-column in stream order and slightly higher
        # so raw PDF stream order and naive y-order both put right before left.
        page1.insert_textbox(
            fitz.Rect(330, 130, 560, 300),
            (
                "RIGHT_COL_MARKER: Evaluation metrics and ablation studies "
                "across benchmarks."
            ),
            fontsize=11,
        )
        page1.insert_textbox(
            fitz.Rect(40, 135, 270, 210),
            "LEFT_COL_MARKER: Problem formulation and model architecture.",
            fontsize=11,
        )
        page1.insert_textbox(
            fitz.Rect(40, 230, 270, 320),
            "LEFT_COL_SECOND: Grounded citation verification details.",
            fontsize=11,
        )

        page2 = doc.new_page(width=600, height=800)
        page2.insert_textbox(
            fitz.Rect(40, 60, 560, 140),
            "SECOND_PAGE_MARKER: Experimental conclusions and limitations.",
            fontsize=11,
        )

        return doc.tobytes()


class TestExtractTextColumnSafe:
    def test_preserves_page_markers_and_column_reading_order(self) -> None:
        pdf_bytes = _build_two_column_test_pdf()
        extracted = extract_text_column_safe(pdf_bytes)

        assert "[[PAGE 1]]" in extracted
        assert "[[PAGE 2]]" in extracted

        page1_pos = extracted.index("[[PAGE 1]]")
        title_pos = extracted.index("FULL_WIDTH_TITLE")
        left_pos = extracted.index("LEFT_COL_MARKER")
        left_second_pos = extracted.index("LEFT_COL_SECOND")
        right_pos = extracted.index("RIGHT_COL_MARKER")
        page2_pos = extracted.index("[[PAGE 2]]")
        second_page_text_pos = extracted.index("SECOND_PAGE_MARKER")

        assert (
            page1_pos
            < title_pos
            < left_pos
            < left_second_pos
            < right_pos
            < page2_pos
            < second_page_text_pos
        )

    def test_blank_or_image_only_pdf_raises(self) -> None:
        with fitz.open() as doc:
            doc.new_page(width=600, height=800)
            pdf_bytes = doc.tobytes()

        with pytest.raises(ValueError, match="no extractable text"):
            extract_text_column_safe(pdf_bytes)

    def test_corrupted_pdf_raises(self) -> None:
        with pytest.raises(ValueError, match="Failed to parse"):
            extract_text_column_safe(b"%PDF-1.4\ncorrupted-binary-payload")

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

    def test_text_fidelity_and_centered_narrow_title(self) -> None:
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=800)
            # Centered short title (< 60% width) straddling the page midpoint (300)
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
        assert heading not in stripped
        assert "[1] Vaswani" not in stripped

    def test_preserves_limitations_conclusion_and_inline_references(self) -> None:
        text = (
            "[[PAGE 1]]\n"
            "We compare against prior references in the literature.\n\n"
            "6. Limitations\n"
            "Context window size remains bounded.\n\n"
            "7. Conclusion\n"
            "We conclude with open questions.\n"
        )
        stripped = strip_references_and_appendices(text)
        assert stripped == text

    def test_ignores_toc_lines_and_never_returns_empty_string(self) -> None:
        toc_text = (
            "[[PAGE 1]]\n"
            "Table of Contents\n"
            "References .......... 10\n"
            "Appendix A: Proofs .......... 12\n\n"
            "1. Introduction\n"
            "Body text stays intact.\n"
        )
        assert strip_references_and_appendices(toc_text) == toc_text

        heading_only = "References\n[1] Vaswani et al., 2017.\n"
        assert strip_references_and_appendices(heading_only) == heading_only


class TestConfigAndSchemasValidation:
    @pytest.mark.parametrize("bad_value", ["0", "-5", "abc"])
    def test_config_rejects_non_positive_or_invalid_ints(
        self, monkeypatch: pytest.MonkeyPatch, bad_value: str
    ) -> None:
        monkeypatch.setenv("MAX_CHARS", bad_value)
        with pytest.raises(ValueError):
            config._get_positive_int_env("MAX_CHARS", 30000)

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
