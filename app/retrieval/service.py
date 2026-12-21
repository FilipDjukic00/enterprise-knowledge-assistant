from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Document
from app.ingestion.embedding_service import EMBEDDING_DIMENSION


def vector_search(
    db: Session,
    query_embedding: list[float],
    user_role: str,
    organization_id: int,
    limit: int = 5,
) -> list[tuple[Chunk, float]]:
    """Find the most semantically similar chunks accessible to a user."""

    if len(query_embedding) != EMBEDDING_DIMENSION:
        raise ValueError(f"Query embedding must have {EMBEDDING_DIMENSION} dimensions.")

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    distance = Chunk.embedding.cosine_distance(query_embedding)

    statement = (
        select(Chunk, distance.label("distance"))
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.embedding.is_not(None),
            Document.organization_id == organization_id,
            Document.allowed_roles.contains([user_role]),
        )
        .order_by(distance.asc())
        .limit(limit)
    )

    results = db.execute(statement).all()

    return [(chunk, float(distance)) for chunk, distance in results]


def full_text_search(
    db: Session,
    query: str,
    user_role: str,
    organization_id: int,
    limit: int = 5,
) -> list[tuple[Chunk, float]]:
    """Find chunks matching the query keywords accessible to a user."""

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    search_query = func.plainto_tsquery("english", query)
    rank = func.ts_rank(Chunk.search_vector, search_query)

    statement = (
        select(Chunk, rank.label("rank"))
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.search_vector.op("@@")(search_query),
            Document.organization_id == organization_id,
            Document.allowed_roles.contains([user_role]),
        )
        .order_by(rank.desc())
        .limit(limit)
    )

    results = db.execute(statement).all()

    return [(chunk, float(score)) for chunk, score in results]


def hybrid_search(
    db: Session,
    query: str,
    query_embedding: list[float],
    user_role: str,
    organization_id: int,
    limit: int = 5,
    candidate_limit: int = 20,
    rrf_k: int = 60,
) -> list[tuple[Chunk, float]]:
    """Combine vector and full-text search results using RRF."""

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    if candidate_limit <= 0:
        raise ValueError("Candidate limit must be greater than zero.")

    if isinstance(rrf_k, bool) or not isinstance(rrf_k, int) or rrf_k <= 0:
        raise ValueError("RRF constant must be a positive integer.")

    vector_results = vector_search(
        db,
        query_embedding,
        user_role,
        organization_id,
        limit=candidate_limit,
    )

    full_text_results = full_text_search(
        db,
        query,
        user_role,
        organization_id,
        limit=candidate_limit,
    )

    scores = defaultdict(float)
    chunks_by_id = {}

    for results in (vector_results, full_text_results):
        for rank, (chunk, _) in enumerate(results, start=1):
            scores[chunk.id] += 1 / (rrf_k + rank)
            chunks_by_id[chunk.id] = chunk

    ranked_chunks = sorted(
        chunks_by_id,
        key=lambda chunk_id: (-scores[chunk_id], str(chunk_id)),
    )

    return [(chunks_by_id[chunk_id], scores[chunk_id]) for chunk_id in ranked_chunks[:limit]]
