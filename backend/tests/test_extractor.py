"""Unit tests for backend/app/extractor.py."""

from pathlib import Path
import sys

import pymupdf as fitz
import pytest

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app import extractor
from app.extractor import (
    extract_text_column_safe,
    parse_arxiv_id,
    strip_references_and_appendices,
    validate_pdf_bytes,
)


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
            "https://evil.com/abs/1706.03762",
            "https://arxiv.org.evil.com/abs/1706.03762",
            "file:///etc/passwd",
            "http://localhost:8000/abs/1706.03762",
            "https://arxiv.org:8443/abs/1706.03762",
            "https://user@arxiv.org/abs/1706.03762",
            "https://arxiv.org/user/1706.03762",
            "not-an-arxiv-id",
        ],
    )
    def test_rejects_ssrf_and_invalid_inputs(self, bad_input: str) -> None:
        with pytest.raises(ValueError):
            parse_arxiv_id(bad_input)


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
    """Create a 2-page in-memory PDF with a full-width title and two columns on page 1."""
    with fitz.open() as doc:
        page1 = doc.new_page(width=600, height=800)
        # Full-width title spanning > 60% of the 600pt page width
        page1.insert_textbox(
            fitz.Rect(40, 40, 560, 100),
            "FULL_WIDTH_TITLE: Column-Safe Knowledge Graph Extraction Across Academic Layouts",
            fontsize=14,
        )
        # Insert right-column before left-column in stream order and slightly higher
        # so raw PDF stream order and naive y-order both put right before left.
        page1.insert_textbox(
            fitz.Rect(330, 130, 560, 300),
            "RIGHT_COL_MARKER: Evaluation metrics and ablation studies across benchmarks.",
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


class TestStripReferencesAndAppendices:
    @pytest.mark.parametrize("heading", ["References", "7. Bibliography", "Appendix A"])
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
