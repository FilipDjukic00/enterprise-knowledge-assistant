import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Document
from app.ingestion.pdf_loader import ExtractedPage
from app.ingestion.service import (
    DocumentAlreadyExistsError,
    EmptyPDFError,
    ingest_pdf,
)


def test_ingest_pdf_saves_document_and_chunks(
    db_session: Session,
    tmp_path,
    monkeypatch,
):
    pdf_path = tmp_path / "risk_policy.pdf"
    pdf_path.write_bytes(b"fake pdf content")

    pages = [
        ExtractedPage(
            page_number=1,
            text="Credit risk assessment policy.",
        ),
        ExtractedPage(
            page_number=2,
            text="Loan approval requirements.",
        ),
    ]

    monkeypatch.setattr(
        "app.ingestion.service.extract_pdf_pages",
        lambda _: pages,
    )

    document = ingest_pdf(
        db=db_session,
        pdf_path=pdf_path,
        title="Credit Risk Policy",
        category="Risk Management",
        allowed_roles=["Employee", "Risk Analyst"],
    )

    assert document.id is not None
    assert document.title == "Credit Risk Policy"
    assert document.filename == "risk_policy.pdf"
    assert document.status == "pending"
    assert document.allowed_roles == ["Employee", "Risk Analyst"]
    assert len(document.chunks) == 2

    assert document.chunks[0].page_number == 1
    assert document.chunks[0].content == "Credit risk assessment policy."

    assert document.chunks[1].page_number == 2
    assert document.chunks[1].content == "Loan approval requirements."

    assert all(chunk.embedding is None for chunk in document.chunks)


def test_ingest_pdf_rejects_duplicate(
    db_session: Session,
    tmp_path,
    monkeypatch,
):
    pdf_path = tmp_path / "policy.pdf"
    pdf_path.write_bytes(b"same pdf content")

    monkeypatch.setattr(
        "app.ingestion.service.extract_pdf_pages",
        lambda _: [
            ExtractedPage(
                page_number=1,
                text="Policy document content.",
            )
        ],
    )

    ingestion_args = {
        "db": db_session,
        "pdf_path": pdf_path,
        "title": "Policy",
        "category": "General",
        "allowed_roles": ["Employee"],
    }

    ingest_pdf(**ingestion_args)

    with pytest.raises(DocumentAlreadyExistsError):
        ingest_pdf(**ingestion_args)


def test_ingest_pdf_rejects_empty_pdf(
    db_session: Session,
    tmp_path,
    monkeypatch,
):
    pdf_path = tmp_path / "empty.pdf"
    pdf_path.write_bytes(b"fake pdf content")

    monkeypatch.setattr(
        "app.ingestion.service.extract_pdf_pages",
        lambda _: [
            ExtractedPage(page_number=1, text=""),
        ],
    )

    with pytest.raises(EmptyPDFError):
        ingest_pdf(
            db=db_session,
            pdf_path=pdf_path,
            title="Empty Document",
            category="General",
            allowed_roles=["Employee"],
        )

    document_count = db_session.scalar(select(func.count()).select_from(Document))

    assert document_count == 0


def test_ingest_pdf_rolls_back_after_database_error(
    db_session: Session,
    tmp_path,
    monkeypatch,
):
    pdf_path = tmp_path / "rollback.pdf"
    pdf_path.write_bytes(b"fake pdf content")

    monkeypatch.setattr(
        "app.ingestion.service.extract_pdf_pages",
        lambda _: [
            ExtractedPage(
                page_number=1,
                text="Document content for rollback test.",
            )
        ],
    )

    def fail_commit():
        raise RuntimeError("Simulated database error")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(RuntimeError, match="Simulated database error"):
        ingest_pdf(
            db=db_session,
            pdf_path=pdf_path,
            title="Rollback Test",
            category="General",
            allowed_roles=["Employee"],
        )

    document_count = db_session.scalar(select(func.count()).select_from(Document))

    chunk_count = db_session.scalar(select(func.count()).select_from(Chunk))

    assert document_count == 0
    assert chunk_count == 0
