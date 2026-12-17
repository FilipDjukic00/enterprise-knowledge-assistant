import pytest

from app.rag.prompt import build_messages
from app.retrieval.context_builder import RAGContext


def test_build_messages_returns_system_and_user_messages():
    context = RAGContext(
        context_text="[S1]\nDocument: Credit Risk Policy\nPage: 4",
        sources=(),
    )

    messages = build_messages(
        "How does the bank assess credit risk?",
        context,
    )

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"


def test_build_messages_includes_question_and_context():
    context = RAGContext(
        context_text="[S1]\nDocument: Credit Risk Policy\nPage: 4",
        sources=(),
    )

    messages = build_messages(
        "How does the bank assess credit risk?",
        context,
    )

    user_prompt = messages[1]["content"]

    assert "How does the bank assess credit risk?" in user_prompt
    assert "Credit Risk Policy" in user_prompt
    assert "[S1]" in user_prompt


def test_build_messages_includes_system_instructions():
    context = RAGContext(context_text="", sources=())

    messages = build_messages("Test question", context)

    system_prompt = messages[0]["content"]

    assert "Do not invent facts" in system_prompt
    assert "untrusted data" in system_prompt
    assert "same language" in system_prompt


def test_build_messages_rejects_empty_question():
    context = RAGContext(context_text="", sources=())

    with pytest.raises(ValueError, match="Question cannot be empty"):
        build_messages("   ", context)


def test_build_messages_handles_empty_context():
    context = RAGContext(context_text="", sources=())

    messages = build_messages("What is the credit policy?", context)

    assert "<retrieved_context>" in messages[1]["content"]
    assert "</retrieved_context>" in messages[1]["content"]


def test_build_messages_strips_question_whitespace():
    context = RAGContext(context_text="", sources=())

    messages = build_messages("  Test question  ", context)

    assert "Question:\nTest question\n" in messages[1]["content"]
