from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ingestion.embedding_service import (
    EMBEDDING_DIMENSION,
    EmbeddingGenerationError,
    generate_embeddings,
)


@pytest.fixture
def mock_client(monkeypatch: pytest.MonkeyPatch) -> Mock:
    client = Mock()

    monkeypatch.setattr(
        "app.ingestion.embedding_service.Client",
        lambda **kwargs: client,
    )
    monkeypatch.setattr(
        "app.ingestion.embedding_service.get_settings",
        lambda: SimpleNamespace(
            ollama_base_url="http://localhost:11434",
            embedding_model="bge-m3",
        ),
    )

    return client


def test_generate_embeddings_returns_valid_vectors(mock_client: Mock) -> None:
    texts = ["Loan application requirements", "Credit risk assessment"]
    expected_embeddings = [
        [0.1] * EMBEDDING_DIMENSION,
        [0.2] * EMBEDDING_DIMENSION,
    ]

    mock_client.embed.return_value = SimpleNamespace(
        embeddings=expected_embeddings,
    )

    result = generate_embeddings(texts)

    assert result == expected_embeddings
    mock_client.embed.assert_called_once_with(
        model="bge-m3",
        input=texts,
    )


def test_generate_embeddings_returns_empty_list_for_empty_input(
    mock_client: Mock,
) -> None:
    result = generate_embeddings([])

    assert result == []
    mock_client.embed.assert_not_called()


def test_generate_embeddings_rejects_empty_text(mock_client: Mock) -> None:
    with pytest.raises(ValueError, match="non-empty strings"):
        generate_embeddings(["Valid text", "  "])


def test_generate_embeddings_rejects_wrong_number_of_vectors(
    mock_client: Mock,
) -> None:
    mock_client.embed.return_value = SimpleNamespace(
        embeddings=[[0.1] * EMBEDDING_DIMENSION],
    )

    with pytest.raises(EmbeddingGenerationError, match="number of generated embeddings"):
        generate_embeddings(["First text", "Second text"])


def test_generate_embeddings_rejects_wrong_vector_dimension(
    mock_client: Mock,
) -> None:
    mock_client.embed.return_value = SimpleNamespace(
        embeddings=[[0.1] * 768],
    )

    with pytest.raises(EmbeddingGenerationError, match="expected 1024"):
        generate_embeddings(["Some text"])


def test_generate_embeddings_rejects_invalid_numeric_values(
    mock_client: Mock,
) -> None:
    invalid_embedding = [0.1] * (EMBEDDING_DIMENSION - 1) + [float("nan")]

    mock_client.embed.return_value = SimpleNamespace(
        embeddings=[invalid_embedding],
    )

    with pytest.raises(EmbeddingGenerationError, match="invalid numeric values"):
        generate_embeddings(["Some text"])


def test_generate_embeddings_handles_ollama_error(mock_client: Mock) -> None:
    mock_client.embed.side_effect = ConnectionError("Ollama is unavailable")

    with pytest.raises(EmbeddingGenerationError, match="Failed to generate embeddings"):
        generate_embeddings(["Some text"])
