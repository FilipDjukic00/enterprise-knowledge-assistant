from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from ollama import RequestError, ResponseError

from app.rag import llm_service
from app.rag.llm_service import LLMGenerationError, generate_answer


@pytest.fixture
def messages():
    return [
        {
            "role": "system",
            "content": "Answer using the provided context.",
        },
        {
            "role": "user",
            "content": "What is the credit policy?",
        },
    ]


@pytest.fixture
def mock_ollama(monkeypatch):
    client = MagicMock()
    settings = SimpleNamespace(
        ollama_base_url="http://localhost:11434",
        llm_model="qwen3:4b",
    )

    monkeypatch.setattr(
        llm_service,
        "Client",
        MagicMock(return_value=client),
    )
    monkeypatch.setattr(
        llm_service,
        "get_settings",
        lambda: settings,
    )

    return client


def test_generate_answer_returns_model_response(messages, mock_ollama):
    mock_ollama.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content="The bank evaluates credit risk.")
    )

    result = generate_answer(messages)

    assert result == "The bank evaluates credit risk."


def test_generate_answer_uses_configured_model_and_url(
    messages,
    mock_ollama,
):
    mock_ollama.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content="Generated answer.")
    )

    client_class = llm_service.Client

    generate_answer(messages)

    client_class.assert_called_once_with(host="http://localhost:11434")
    mock_ollama.chat.assert_called_once_with(
        model="qwen3:4b",
        messages=messages,
    )


def test_generate_answer_strips_response_whitespace(messages, mock_ollama):
    mock_ollama.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content="  Generated answer.  ")
    )

    result = generate_answer(messages)

    assert result == "Generated answer."


def test_generate_answer_rejects_empty_response(messages, mock_ollama):
    mock_ollama.chat.return_value = SimpleNamespace(message=SimpleNamespace(content="   "))

    with pytest.raises(LLMGenerationError, match="empty or invalid"):
        generate_answer(messages)


def test_generate_answer_rejects_non_string_response(
    messages,
    mock_ollama,
):
    mock_ollama.chat.return_value = SimpleNamespace(message=SimpleNamespace(content=None))

    with pytest.raises(LLMGenerationError, match="empty or invalid"):
        generate_answer(messages)


def test_generate_answer_handles_request_error(messages, mock_ollama):
    mock_ollama.chat.side_effect = RequestError("Connection refused")

    with pytest.raises(LLMGenerationError, match="Failed to generate"):
        generate_answer(messages)


def test_generate_answer_handles_response_error(messages, mock_ollama):
    mock_ollama.chat.side_effect = ResponseError(
        "Model not found",
        status_code=404,
    )

    with pytest.raises(LLMGenerationError, match="Failed to generate"):
        generate_answer(messages)


def test_generate_answer_rejects_empty_messages():
    with pytest.raises(ValueError, match="non-empty list"):
        generate_answer([])


def test_generate_answer_requires_user_message():
    messages = [
        {
            "role": "system",
            "content": "System instructions.",
        }
    ]

    with pytest.raises(ValueError, match="user message"):
        generate_answer(messages)


def test_generate_answer_rejects_invalid_role():
    messages = [
        {
            "role": "invalid",
            "content": "Some content.",
        },
        {
            "role": "user",
            "content": "A question.",
        },
    ]

    with pytest.raises(ValueError, match="Invalid message role"):
        generate_answer(messages)


def test_generate_answer_rejects_empty_message_content():
    messages = [
        {
            "role": "user",
            "content": "   ",
        }
    ]

    with pytest.raises(ValueError, match="content cannot be empty"):
        generate_answer(messages)
