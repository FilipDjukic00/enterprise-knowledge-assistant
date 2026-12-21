from uuid import uuid4

import pytest

from app.db.models import Chunk, Document, Organization
from app.retrieval.service import full_text_search


def create_document(
    db_session,
    organization_id: int,
    title: str,
    allowed_roles: list[str],
    contents: list[str],
) -> list[Chunk]:
    """Create a document with chunks for full-text search tests."""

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
            content=content,
            embedding=None,
        )
        for index, content in enumerate(contents)
    ]

    db_session.add_all(chunks)
    db_session.flush()

    return chunks


def test_full_text_search_returns_matching_chunks(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Credit Risk Policy",
        ["Employee"],
        [
            "Credit risk management is important for financial institutions.",
            "Employee vacation policy and annual leave.",
            "Credit risk assessment requires careful analysis.",
        ],
    )

    results = full_text_search(
        db_session,
        query="credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 2
    assert all("credit risk" in chunk.content.lower() for chunk, _ in results)


def test_full_text_search_ranks_more_relevant_chunks_higher(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Ranking Test",
        ["Employee"],
        [
            "Credit risk.",
            "Credit risk management and credit risk assessment.",
            "General financial information.",
        ],
    )

    results = full_text_search(
        db_session,
        query="credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 2
    assert results[0][0].content == ("Credit risk management and credit risk assessment.")
    assert results[0][1] >= results[1][1]


def test_full_text_search_excludes_unauthorized_documents(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Employee Document",
        ["Employee"],
        ["Credit risk management for employees."],
    )

    create_document(
        db_session,
        test_organization.id,
        "Risk Analyst Document",
        ["Risk Analyst"],
        ["Credit risk assessment for analysts."],
    )

    results = full_text_search(
        db_session,
        query="credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert results[0][0].content.startswith("Credit risk management")


def test_full_text_search_respects_limit(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Limit Test",
        ["Employee"],
        [
            "Credit risk management.",
            "Credit risk assessment.",
            "Credit risk analysis.",
        ],
    )

    results = full_text_search(
        db_session,
        query="credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
        limit=2,
    )

    assert len(results) == 2


def test_full_text_search_isolates_organizations(db_session, test_organization):
    other_organization = Organization(name="Other Test Organization")
    db_session.add(other_organization)
    db_session.flush()

    create_document(
        db_session,
        test_organization.id,
        "Organization A Document",
        ["Employee"],
        ["Credit risk policy for organization A."],
    )

    create_document(
        db_session,
        other_organization.id,
        "Organization B Document",
        ["Employee"],
        ["Credit risk policy for organization B."],
    )

    results = full_text_search(
        db_session,
        query="credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert "organization a" in results[0][0].content.lower()


def test_full_text_search_rejects_empty_query(db_session, test_organization):
    with pytest.raises(ValueError, match="cannot be empty"):
        full_text_search(
            db_session,
            query="   ",
            user_role="Employee",
            organization_id=test_organization.id,
        )


@pytest.mark.parametrize("limit", [0, -1])
def test_full_text_search_rejects_invalid_limit(db_session, test_organization, limit):
    with pytest.raises(ValueError, match="greater than zero"):
        full_text_search(
            db_session,
            query="credit risk",
            user_role="Employee",
            organization_id=test_organization.id,
            limit=limit,
        )
