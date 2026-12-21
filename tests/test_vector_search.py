from uuid import uuid4

import pytest

from app.db.models import Chunk, Document, Organization
from app.ingestion.embedding_service import EMBEDDING_DIMENSION
from app.retrieval.service import vector_search


def create_document(
    db_session,
    organization_id: int,
    title: str,
    allowed_roles: list[str],
    embeddings: list[list[float] | None],
) -> list[Chunk]:
    """Create a document with chunks for retrieval tests."""

    document = Document(
        organization_id=organization_id,
        title=title,
        filename=f"{title.lower().replace(' ', '_')}.pdf",
        category="test",
        storage_path=f"test/{uuid4().hex}.pdf",
        checksum=uuid4().hex,
        allowed_roles=allowed_roles,
    )

    db_session.add(document)
    db_session.flush()

    chunks = [
        Chunk(
            document_id=document.id,
            chunk_index=index,
            page_number=1,
            content=f"{title} - chunk {index}",
            embedding=embedding,
        )
        for index, embedding in enumerate(embeddings)
    ]

    db_session.add_all(chunks)
    db_session.flush()

    return chunks


def make_embedding(first_value: float, second_value: float = 0.0) -> list[float]:
    """Create a 1024-dimensional test embedding."""

    return [first_value, second_value] + [0.0] * (EMBEDDING_DIMENSION - 2)


def test_vector_search_returns_nearest_chunks(db_session, test_organization):
    query_embedding = make_embedding(1.0)

    create_document(
        db_session,
        test_organization.id,
        "Vector Search Test",
        ["Employee"],
        [
            make_embedding(0.0, 1.0),
            make_embedding(-1.0),
            make_embedding(1.0),
        ],
    )

    results = vector_search(
        db_session,
        query_embedding,
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 3
    assert results[0][0].content.endswith("chunk 2")
    assert results[1][0].content.endswith("chunk 0")
    assert results[2][0].content.endswith("chunk 1")

    distances = [distance for _, distance in results]
    assert distances == sorted(distances)


def test_vector_search_respects_limit(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Limit Test",
        ["Employee"],
        [
            make_embedding(1.0),
            make_embedding(0.9, 0.1),
            make_embedding(0.8, 0.2),
        ],
    )

    results = vector_search(
        db_session,
        make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
        limit=2,
    )

    assert len(results) == 2


def test_vector_search_excludes_unauthorized_documents(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Employee Document",
        ["Employee"],
        [make_embedding(1.0)],
    )

    create_document(
        db_session,
        test_organization.id,
        "Risk Analyst Document",
        ["Risk Analyst"],
        [make_embedding(1.0)],
    )

    results = vector_search(
        db_session,
        make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert results[0][0].content.startswith("Employee Document")


def test_vector_search_ignores_chunks_without_embeddings(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Null Embedding Test",
        ["Employee"],
        [
            None,
            make_embedding(1.0),
        ],
    )

    results = vector_search(
        db_session,
        make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert results[0][0].embedding is not None


def test_vector_search_isolates_organizations(db_session, test_organization):
    other_organization = Organization(name="Other Test Organization")
    db_session.add(other_organization)
    db_session.flush()

    create_document(
        db_session,
        test_organization.id,
        "Organization A Document",
        ["Employee"],
        [make_embedding(1.0)],
    )

    create_document(
        db_session,
        other_organization.id,
        "Organization B Document",
        ["Employee"],
        [make_embedding(1.0)],
    )

    results = vector_search(
        db_session,
        make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert results[0][0].content.startswith("Organization A Document")


def test_vector_search_rejects_invalid_embedding_dimensions(db_session, test_organization):
    with pytest.raises(ValueError, match="1024 dimensions"):
        vector_search(
            db_session,
            [0.1, 0.2, 0.3],
            user_role="Employee",
            organization_id=test_organization.id,
        )


@pytest.mark.parametrize("limit", [0, -1])
def test_vector_search_rejects_invalid_limit(db_session, test_organization, limit):
    with pytest.raises(ValueError, match="greater than zero"):
        vector_search(
            db_session,
            make_embedding(1.0),
            user_role="Employee",
            organization_id=test_organization.id,
            limit=limit,
        )
