"""Tests for the pure PDF conversion helpers."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from custom_components.pdf_to_text.converter import (
    PdfNoTextError,
    PdfPasswordError,
    clean_text,
    convert_pdf,
    is_pdf,
    parse_pages,
)


def test_parse_pages() -> None:
    """Page ranges are parsed into zero-based indexes."""
    assert parse_pages(None, 5) == [0, 1, 2, 3, 4]
    assert parse_pages("1-3,5", 5) == [0, 1, 2, 4]
    assert parse_pages("4, 2", 5) == [1, 3]

    with pytest.raises(ValueError):
        parse_pages("0", 5)
    with pytest.raises(ValueError):
        parse_pages("5-9", 5)
    with pytest.raises(ValueError):
        parse_pages("abc", 5)


def test_clean_text() -> None:
    """Text cleanup keeps table spacing but removes noise."""
    assert clean_text(" a  b  \r\n\r\n\r\nc\x00") == " a  b\n\nc"


def test_convert_pdf_layout_and_pages(pdf_factory, tmp_path: Path) -> None:
    """The converter preserves columns and can select pages."""
    pdf_path = pdf_factory(tmp_path, pages=2)

    text, total_pages, converted_pages = convert_pdf(pdf_path)
    assert total_pages == 2
    assert converted_pages == 2
    assert "Hello from PDF" in text
    assert "Page 2" in text
    assert re.search(r"Alice\s+30", text)
    assert re.search(r"Bob\s+25", text)

    selected, total_pages, converted_pages = convert_pdf(pdf_path, pages="2")
    assert total_pages == 2
    assert converted_pages == 1
    assert "Page 2" in selected
    assert "Hello from PDF" not in selected


def test_convert_pdf_from_bytes(pdf_factory, tmp_path: Path) -> None:
    """PDF bytes can be converted directly."""
    pdf_path = pdf_factory(tmp_path)
    data = pdf_path.read_bytes()

    assert is_pdf(data)
    assert not is_pdf(b"<html>not a pdf</html>")

    text, _, _ = convert_pdf(data)
    assert "Alice" in text


def test_convert_pdf_without_text(pdf_factory, tmp_path: Path) -> None:
    """A PDF without a text layer raises a clear error."""
    pdf_path = pdf_factory(tmp_path, with_text=False)

    with pytest.raises(PdfNoTextError):
        convert_pdf(pdf_path)


def test_convert_encrypted_pdf(pdf_factory, tmp_path: Path) -> None:
    """Encrypted PDFs require the correct password."""
    pdf_path = pdf_factory(tmp_path, encrypt="secret")

    with pytest.raises(PdfPasswordError):
        convert_pdf(pdf_path)

    with pytest.raises(PdfPasswordError):
        convert_pdf(pdf_path, password="wrong")

    text, _, _ = convert_pdf(pdf_path, password="secret")
    assert "Alice" in text
