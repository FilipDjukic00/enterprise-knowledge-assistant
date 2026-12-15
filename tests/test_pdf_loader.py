import pytest
from pypdf import PdfWriter

from app.ingestion.pdf_loader import (
    PDFExtractionError,
    extract_pdf_pages,
)


def test_extract_pdf_pages_returns_page_numbers(tmp_path):
    pdf_path = tmp_path / "sample.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)

    with pdf_path.open("wb") as pdf_file:
        writer.write(pdf_file)

    pages = extract_pdf_pages(pdf_path)

    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert pages[1].page_number == 2


def test_extract_pdf_pages_raises_error_for_missing_file(tmp_path):
    pdf_path = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError):
        extract_pdf_pages(pdf_path)


def test_extract_pdf_pages_raises_error_for_invalid_pdf(tmp_path):
    pdf_path = tmp_path / "invalid.pdf"
    pdf_path.write_text("This is not a PDF file.", encoding="utf-8")

    with pytest.raises(PDFExtractionError):
        extract_pdf_pages(pdf_path)


def test_extract_pdf_pages_extracts_and_strips_text(tmp_path, monkeypatch):
    from app.ingestion import pdf_loader

    pdf_path = tmp_path / "sample.pdf"
    pdf_path.touch()

    class FakePage:
        def __init__(self, text):
            self.text = text

        def extract_text(self):
            return self.text

    class FakeReader:
        is_encrypted = False

        pages = [
            FakePage("  First page content.  "),
            FakePage("Second page content."),
            FakePage("   "),
        ]

    monkeypatch.setattr(
        pdf_loader,
        "PdfReader",
        lambda _: FakeReader(),
    )

    pages = pdf_loader.extract_pdf_pages(pdf_path)

    assert len(pages) == 3
    assert pages[0].page_number == 1
    assert pages[0].text == "First page content."
    assert pages[1].page_number == 2
    assert pages[1].text == "Second page content."
    assert pages[2].page_number == 3
    assert pages[2].text == ""
