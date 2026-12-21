from uuid import uuid4

import pytest

from app.db.models import Chunk, Document, Organization
from app.ingestion.embedding_service import EMBEDDING_DIMENSION
from app.retrieval.service import (
    full_text_search,
    hybrid_search,
    vector_search,
)


def make_embedding(first_value: float, second_value: float = 0.0) -> list[float]:
    """Create a 1024-dimensional test embedding."""

    return [first_value, second_value] + [0.0] * (EMBEDDING_DIMENSION - 2)


def create_document(
    db_session,
    organization_id: int,
    title: str,
    allowed_roles: list[str],
    chunks_data: list[tuple[str, list[float] | None]],
) -> list[Chunk]:
    """Create a document with chunks for hybrid search tests."""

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
            embedding=embedding,
        )
        for index, (content, embedding) in enumerate(chunks_data)
    ]

    db_session.add_all(chunks)
    db_session.flush()

    return chunks


def test_hybrid_search_combines_vector_and_full_text_results(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Hybrid Combination Test",
        ["Employee"],
        [
            ("Credit risk management and assessment.", make_embedding(1.0)),
            ("General financial information.", make_embedding(0.9, 0.1)),
            ("Credit risk analysis.", make_embedding(0.0, 1.0)),
        ],
    )

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    vector_results = vector_search(
        db_session,
        make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
        limit=20,
    )

    full_text_results = full_text_search(
        db_session,
        "credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
        limit=20,
    )

    expected_ids = {chunk.id for chunk, _ in vector_results} | {
        chunk.id for chunk, _ in full_text_results
    }

    actual_ids = {chunk.id for chunk, _ in results}

    assert actual_ids == expected_ids


def test_hybrid_search_ranks_chunks_found_by_both_searches_higher(db_session, test_organization):
    chunks = create_document(
        db_session,
        test_organization.id,
        "RRF Ranking Test",
        ["Employee"],
        [
            ("Credit risk management and credit risk assessment.", make_embedding(1.0)),
            ("General financial information.", make_embedding(0.9, 0.1)),
            ("Credit risk analysis.", make_embedding(0.0, 1.0)),
        ],
    )

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    vector_ids = {
        chunk.id
        for chunk, _ in vector_search(
            db_session,
            make_embedding(1.0),
            user_role="Employee",
            organization_id=test_organization.id,
            limit=20,
        )
    }

    full_text_ids = {
        chunk.id
        for chunk, _ in full_text_search(
            db_session,
            "credit risk",
            user_role="Employee",
            organization_id=test_organization.id,
            limit=20,
        )
    }

    shared_ids = vector_ids & full_text_ids

    assert shared_ids
    assert results[0][0].id in shared_ids
    assert results[0][0].id == chunks[0].id


def test_hybrid_search_calculates_rrf_scores(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "RRF Score Test",
        ["Employee"],
        [
            ("Credit risk management.", make_embedding(1.0)),
            ("Credit risk assessment.", make_embedding(0.0, 1.0)),
        ],
    )

    vector_results = vector_search(
        db_session,
        make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
        limit=20,
    )

    full_text_results = full_text_search(
        db_session,
        "credit risk",
        user_role="Employee",
        organization_id=test_organization.id,
        limit=20,
    )

    expected_scores = {}

    for search_results in (vector_results, full_text_results):
        for rank, (chunk, _) in enumerate(search_results, start=1):
            expected_scores[chunk.id] = expected_scores.get(chunk.id, 0.0) + 1 / (60 + rank)

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    for chunk, score in results:
        assert score == pytest.approx(expected_scores[chunk.id])


def test_hybrid_search_returns_results_when_only_vector_search_matches(
    db_session, test_organization
):
    create_document(
        db_session,
        test_organization.id,
        "Vector Only Test",
        ["Employee"],
        [
            ("General financial information.", make_embedding(1.0)),
            ("Another unrelated document passage.", make_embedding(0.9, 0.1)),
        ],
    )

    results = hybrid_search(
        db_session,
        query="nonexistent terminology",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 2
    assert all(score > 0 for _, score in results)


def test_hybrid_search_returns_results_when_only_full_text_matches(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Full Text Only Test",
        ["Employee"],
        [
            ("Credit risk management.", None),
            ("Credit risk assessment.", None),
        ],
    )

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 2
    assert all(score > 0 for _, score in results)


def test_hybrid_search_excludes_unauthorized_documents(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Employee Document",
        ["Employee"],
        [
            ("Credit risk management.", make_embedding(1.0)),
        ],
    )

    create_document(
        db_session,
        test_organization.id,
        "Risk Analyst Document",
        ["Risk Analyst"],
        [
            ("Credit risk assessment.", make_embedding(1.0)),
        ],
    )

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert results[0][0].content == "Credit risk management."


def test_hybrid_search_isolates_organizations(db_session, test_organization):
    other_organization = Organization(name="Other Test Organization")
    db_session.add(other_organization)
    db_session.flush()

    create_document(
        db_session,
        test_organization.id,
        "Organization A Document",
        ["Employee"],
        [
            ("Credit risk policy for organization A.", make_embedding(1.0)),
        ],
    )

    create_document(
        db_session,
        other_organization.id,
        "Organization B Document",
        ["Employee"],
        [
            ("Credit risk policy for organization B.", make_embedding(1.0)),
        ],
    )

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
    )

    assert len(results) == 1
    assert "organization a" in results[0][0].content.lower()


def test_hybrid_search_respects_limit(db_session, test_organization):
    create_document(
        db_session,
        test_organization.id,
        "Hybrid Limit Test",
        ["Employee"],
        [
            ("Credit risk management.", make_embedding(1.0)),
            ("Credit risk assessment.", make_embedding(0.9, 0.1)),
            ("Credit risk analysis.", make_embedding(0.8, 0.2)),
        ],
    )

    results = hybrid_search(
        db_session,
        query="credit risk",
        query_embedding=make_embedding(1.0),
        user_role="Employee",
        organization_id=test_organization.id,
        limit=2,
    )

    assert len(results) == 2


def test_hybrid_search_rejects_empty_query(db_session, test_organization):
    with pytest.raises(ValueError, match="cannot be empty"):
        hybrid_search(
            db_session,
            query="   ",
            query_embedding=make_embedding(1.0),
            user_role="Employee",
            organization_id=test_organization.id,
        )


@pytest.mark.parametrize("limit", [0, -1])
def test_hybrid_search_rejects_invalid_limit(db_session, test_organization, limit):
    with pytest.raises(ValueError, match="greater than zero"):
        hybrid_search(
            db_session,
            query="credit risk",
            query_embedding=make_embedding(1.0),
            user_role="Employee",
            organization_id=test_organization.id,
            limit=limit,
        )


@pytest.mark.parametrize("candidate_limit", [0, -1])
def test_hybrid_search_rejects_invalid_candidate_limit(
    db_session, test_organization, candidate_limit
):
    with pytest.raises(ValueError, match="Candidate limit"):
        hybrid_search(
            db_session,
            query="credit risk",
            query_embedding=make_embedding(1.0),
            user_role="Employee",
            organization_id=test_organization.id,
            candidate_limit=candidate_limit,
        )


@pytest.mark.parametrize("rrf_k", [0, -1, 1.5, True])
def test_hybrid_search_rejects_invalid_rrf_constant(db_session, test_organization, rrf_k):
    with pytest.raises(ValueError, match="RRF constant"):
        hybrid_search(
            db_session,
            query="credit risk",
            query_embedding=make_embedding(1.0),
            user_role="Employee",
            organization_id=test_organization.id,
            rrf_k=rrf_k,
        )
