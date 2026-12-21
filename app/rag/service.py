from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ingestion.embedding_service import generate_embeddings
from app.rag.llm_service import generate_answer
from app.rag.prompt import build_messages
from app.retrieval.context_builder import RetrievedSource, build_context
from app.retrieval.service import hybrid_search

INSUFFICIENT_INFORMATION = (
    "There is insufficient information in the available documents to answer this question."
)


@dataclass(frozen=True)
class RAGResponse:
    answer: str
    sources: tuple[RetrievedSource, ...]


def answer_question(
    db: Session,
    question: str,
    user_role: str,
    organization_id: int,
    limit: int = 5,
) -> RAGResponse:
    """Generate an answer using permission-filtered retrieved documents."""

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question cannot be empty.")

    if not isinstance(user_role, str) or not user_role.strip():
        raise ValueError("User role cannot be empty.")

    cleaned_question = question.strip()

    # 1. Convert the user's question into an embedding.
    query_embeddings = generate_embeddings([cleaned_question])
    query_embedding = query_embeddings[0]

    # 2. Retrieve relevant chunks using hybrid search.
    retrieved_chunks = hybrid_search(
        db=db,
        query=cleaned_question,
        query_embedding=query_embedding,
        user_role=user_role,
        limit=limit,
        organization_id=organization_id,
    )

    # 3. Refuse to generate an answer if no sources were found.
    if not retrieved_chunks:
        return RAGResponse(
            answer=INSUFFICIENT_INFORMATION,
            sources=(),
        )

    # 4. Build the context and preserve source metadata.
    rag_context = build_context(retrieved_chunks)

    # 5. Construct the messages for the LLM.
    messages = build_messages(
        question=cleaned_question,
        rag_context=rag_context,
    )

    # 6. Generate the final answer.
    answer = generate_answer(messages)

    return RAGResponse(
        answer=answer,
        sources=rag_context.sources,
    )
