from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.rag import service as rag_service
from app.rag.service import (
    INSUFFICIENT_INFORMATION,
    RAGResponse,
    answer_question,
)


@pytest.fixture
def mock_rag_dependencies(monkeypatch):
    source = SimpleNamespace(
        source_id="S1",
        document_title="Credit Policy",
        page_number=3,
        content="The bank evaluates credit risk.",
        retrieval_score=0.02,
    )

    rag_context = SimpleNamespace(
        context_text="[S1]\nDocument: Credit Policy",
        sources=(source,),
    )

    dependencies = {
        "generate_embeddings": MagicMock(return_value=[[0.1] * 1024]),
        "hybrid_search": MagicMock(return_value=[("chunk", 0.02)]),
        "build_context": MagicMock(return_value=rag_context),
        "build_messages": MagicMock(
            return_value=[
                {"role": "system", "content": "System instructions."},
                {"role": "user", "content": "What is the credit policy?"},
            ]
        ),
        "generate_answer": MagicMock(return_value="The bank evaluates credit risk. [S1]"),
    }

    for name, mock in dependencies.items():
        monkeypatch.setattr(rag_service, name, mock)

    return dependencies, source


def test_answer_question_returns_answer_and_sources(
    mock_rag_dependencies,
):
    dependencies, source = mock_rag_dependencies

    result = answer_question(
        db=MagicMock(),
        question="What is the credit policy?",
        user_role="Employee",
        organization_id=7,
    )

    assert isinstance(result, RAGResponse)
    assert result.answer == "The bank evaluates credit risk. [S1]"
    assert result.sources == (source,)


def test_answer_question_generates_query_embedding(
    mock_rag_dependencies,
):
    dependencies, _ = mock_rag_dependencies

    answer_question(
        db=MagicMock(),
        question="  What is the credit policy?  ",
        user_role="Employee",
        organization_id=7,
    )

    dependencies["generate_embeddings"].assert_called_once_with(["What is the credit policy?"])


def test_answer_question_calls_hybrid_search_with_user_role_and_organization(
    mock_rag_dependencies,
):
    dependencies, _ = mock_rag_dependencies
    db = MagicMock()

    answer_question(
        db=db,
        question="What is the credit policy?",
        user_role="Risk Analyst",
        organization_id=7,
        limit=3,
    )

    dependencies["hybrid_search"].assert_called_once_with(
        db=db,
        query="What is the credit policy?",
        query_embedding=[0.1] * 1024,
        user_role="Risk Analyst",
        organization_id=7,
        limit=3,
    )


def test_answer_question_builds_context_and_prompt(
    mock_rag_dependencies,
):
    dependencies, _ = mock_rag_dependencies

    answer_question(
        db=MagicMock(),
        question="What is the credit policy?",
        user_role="Employee",
        organization_id=7,
    )

    dependencies["build_context"].assert_called_once_with([("chunk", 0.02)])

    dependencies["build_messages"].assert_called_once_with(
        question="What is the credit policy?",
        rag_context=dependencies["build_context"].return_value,
    )


def test_answer_question_calls_llm_with_constructed_messages(
    mock_rag_dependencies,
):
    dependencies, _ = mock_rag_dependencies

    answer_question(
        db=MagicMock(),
        question="What is the credit policy?",
        user_role="Employee",
        organization_id=7,
    )

    dependencies["generate_answer"].assert_called_once_with(
        dependencies["build_messages"].return_value
    )


def test_answer_question_returns_insufficient_information_when_no_results(
    mock_rag_dependencies,
):
    dependencies, _ = mock_rag_dependencies
    dependencies["hybrid_search"].return_value = []

    result = answer_question(
        db=MagicMock(),
        question="What is the credit policy?",
        user_role="Employee",
        organization_id=7,
    )

    assert result.answer == INSUFFICIENT_INFORMATION
    assert result.sources == ()

    dependencies["build_context"].assert_not_called()
    dependencies["build_messages"].assert_not_called()
    dependencies["generate_answer"].assert_not_called()


def test_answer_question_rejects_empty_question():
    with pytest.raises(ValueError, match="Question cannot be empty"):
        answer_question(
            db=MagicMock(),
            question="   ",
            user_role="Employee",
            organization_id=7,
        )


def test_answer_question_rejects_empty_user_role():
    with pytest.raises(ValueError, match="User role cannot be empty"):
        answer_question(
            db=MagicMock(),
            question="What is the credit policy?",
            user_role="   ",
            organization_id=7,
        )
