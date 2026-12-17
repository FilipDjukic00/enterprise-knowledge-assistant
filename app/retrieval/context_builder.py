from dataclasses import dataclass

from app.db.models import Chunk


@dataclass(frozen=True)
class RetrievedSource:
    """A retrieved document fragment with citation metadata."""

    source_id: str
    document_title: str
    page_number: int
    content: str
    retrieval_score: float


@dataclass(frozen=True)
class RAGContext:
    """Formatted context and source metadata for answer generation."""

    context_text: str
    sources: tuple[RetrievedSource, ...]


def build_context(
    retrieved_chunks: list[tuple[Chunk, float]],
) -> RAGContext:
    """Build LLM context and citation metadata from retrieved chunks."""

    sources = []

    for index, (chunk, score) in enumerate(retrieved_chunks, start=1):
        source = RetrievedSource(
            source_id=f"S{index}",
            document_title=chunk.document.title,
            page_number=chunk.page_number,
            content=chunk.content,
            retrieval_score=score,
        )
        sources.append(source)

    context_parts = []

    for source in sources:
        context_parts.append(
            f"[{source.source_id}]\n"
            f"Document: {source.document_title}\n"
            f"Page: {source.page_number}\n"
            f"Content: {source.content}"
        )

    context_text = "\n\n".join(context_parts)

    return RAGContext(
        context_text=context_text,
        sources=tuple(sources),
    )
