from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str


class PDFExtractionError(Exception):
    """Raised when a PDF cannot be processed."""


def extract_pdf_pages(pdf_path: str | Path) -> list[ExtractedPage]:
    path = Path(pdf_path)

    if not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")

    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise PDFExtractionError(f"Unable to read PDF: {path}") from exc

    if reader.is_encrypted:
        raise PDFExtractionError("Encrypted PDF files are not supported.")

    extracted_pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            raise PDFExtractionError(f"Failed to extract text from page {page_number}.") from exc

        extracted_pages.append(
            ExtractedPage(
                page_number=page_number,
                text=text.strip(),
            )
        )

    return extracted_pages
