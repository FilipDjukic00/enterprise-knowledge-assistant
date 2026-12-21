import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Document, Organization
from app.ingestion.embedding_service import EmbeddingGenerationError
from app.ingestion.pdf_loader import ExtractedPage
from app.ingestion.service import (
    DocumentAlreadyExistsError,
    EmptyPDFError,
    ingest_pdf,
)

EMBEDDING_DIMENSION = 1024


def create_mock_embeddings(texts: list[str]) -> list[list[float]]:
    """Return deterministic embeddings for testing."""
    return [[float(index + 1)] * EMBEDDING_DIMENSION for index, _ in enumerate(texts)]


def test_ingest_pdf_saves_document_and_chunks(
    db_session: Session,
    test_organization: Organization,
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

    embedding_call = {}

    def mock_generate_embeddings(texts: list[str]) -> list[list[float]]:
        embedding_call["texts"] = texts
        return create_mock_embeddings(texts)

    monkeypatch.setattr(
        "app.ingestion.service.generate_embeddings",
        mock_generate_embeddings,
    )

    document = ingest_pdf(
        db=db_session,
        pdf_path=pdf_path,
        title="Credit Risk Policy",
        category="Risk Management",
        allowed_roles=["Employee", "Risk Analyst"],
        organization_id=test_organization.id,
    )

    assert document.id is not None
    assert document.organization_id == test_organization.id
    assert document.title == "Credit Risk Policy"
    assert document.filename == "risk_policy.pdf"
    assert document.status == "ready"
    assert document.allowed_roles == ["Employee", "Risk Analyst"]
    assert len(document.chunks) == 2

    assert document.chunks[0].page_number == 1
    assert document.chunks[0].content == "Credit risk assessment policy."

    assert document.chunks[1].page_number == 2
    assert document.chunks[1].content == "Loan approval requirements."

    assert embedding_call["texts"] == [
        "Credit risk assessment policy.",
        "Loan approval requirements.",
    ]

    assert document.chunks[0].embedding == [1.0] * EMBEDDING_DIMENSION
    assert document.chunks[1].embedding == [2.0] * EMBEDDING_DIMENSION


def test_ingest_pdf_rejects_duplicate(
    db_session: Session,
    test_organization: Organization,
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

    monkeypatch.setattr(
        "app.ingestion.service.generate_embeddings",
        create_mock_embeddings,
    )

    ingestion_args = {
        "db": db_session,
        "pdf_path": pdf_path,
        "title": "Policy",
        "category": "General",
        "allowed_roles": ["Employee"],
        "organization_id": test_organization.id,
    }

    ingest_pdf(**ingestion_args)

    with pytest.raises(DocumentAlreadyExistsError):
        ingest_pdf(**ingestion_args)


def test_ingest_pdf_rejects_empty_pdf(
    db_session: Session,
    test_organization: Organization,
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
            organization_id=test_organization.id,
        )

    document_count = db_session.scalar(select(func.count()).select_from(Document))

    assert document_count == 0


def test_ingest_pdf_rolls_back_after_embedding_error(
    db_session: Session,
    test_organization: Organization,
    tmp_path,
    monkeypatch,
):
    pdf_path = tmp_path / "embedding_error.pdf"
    pdf_path.write_bytes(b"fake pdf content")

    monkeypatch.setattr(
        "app.ingestion.service.extract_pdf_pages",
        lambda _: [
            ExtractedPage(
                page_number=1,
                text="Document content for embedding error test.",
            )
        ],
    )

    def fail_embedding_generation(_: list[str]) -> list[list[float]]:
        raise EmbeddingGenerationError("Simulated Ollama error")

    monkeypatch.setattr(
        "app.ingestion.service.generate_embeddings",
        fail_embedding_generation,
    )

    with pytest.raises(EmbeddingGenerationError, match="Simulated Ollama error"):
        ingest_pdf(
            db=db_session,
            pdf_path=pdf_path,
            title="Embedding Error Test",
            category="General",
            allowed_roles=["Employee"],
            organization_id=test_organization.id,
        )

    document_count = db_session.scalar(select(func.count()).select_from(Document))
    chunk_count = db_session.scalar(select(func.count()).select_from(Chunk))

    assert document_count == 0
    assert chunk_count == 0


def test_ingest_pdf_rolls_back_after_database_error(
    db_session: Session,
    test_organization: Organization,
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

    monkeypatch.setattr(
        "app.ingestion.service.generate_embeddings",
        create_mock_embeddings,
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
            organization_id=test_organization.id,
        )

    document_count = db_session.scalar(select(func.count()).select_from(Document))
    chunk_count = db_session.scalar(select(func.count()).select_from(Chunk))

    assert document_count == 0
    assert chunk_count == 0
