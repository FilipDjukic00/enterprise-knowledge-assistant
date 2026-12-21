import hashlib
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Document
from app.ingestion.chunker import chunk_pages
from app.ingestion.embedding_service import generate_embeddings
from app.ingestion.pdf_loader import extract_pdf_pages


class DocumentAlreadyExistsError(Exception):
    """Raised when the same PDF has already been ingested."""


class EmptyPDFError(Exception):
    """Raised when a PDF contains no extractable text."""


def calculate_checksum(pdf_path: Path) -> str:
    """Calculate the SHA-256 checksum of a PDF file."""
    sha256 = hashlib.sha256()

    with pdf_path.open("rb") as file:
        for block in iter(lambda: file.read(8192), b""):
            sha256.update(block)

    return sha256.hexdigest()


def ingest_pdf(
    db: Session,
    pdf_path: str | Path,
    title: str,
    category: str,
    allowed_roles: list[str],
    organization_id: int,
    original_filename: str | None = None,
) -> Document:
    """Extract, chunk, embed, and save a PDF document."""
    path = Path(pdf_path)

    if not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")

    checksum = calculate_checksum(path)

    existing_document = db.scalar(
        select(Document).where(
            Document.checksum == checksum,
            Document.organization_id == organization_id,
        )
    )

    if existing_document is not None:
        raise DocumentAlreadyExistsError(f"Document has already been ingested: {path.name}")

    try:
        pages = extract_pdf_pages(path)
        chunks = chunk_pages(pages)

        if not chunks:
            raise EmptyPDFError(f"No extractable text found in PDF: {path.name}")

        embeddings = generate_embeddings([chunk.content for chunk in chunks])

        document = Document(
            organization_id=organization_id,
            title=title,
            filename=original_filename or path.name,
            category=category,
            storage_path=str(path.resolve()),
            checksum=checksum,
            allowed_roles=allowed_roles,
            status="ready",
        )

        document.chunks = [
            Chunk(
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                content=chunk.content,
                embedding=embedding,
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]

        db.add(document)
        db.commit()
        db.refresh(document)

        return document

    except Exception:
        db.rollback()
        raise
