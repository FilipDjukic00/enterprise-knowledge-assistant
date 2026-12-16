import math

from ollama import Client

from app.core.config import get_settings

EMBEDDING_DIMENSION = 1024


class EmbeddingGenerationError(Exception):
    """Raised when embedding generation fails."""


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate embeddings for a list of text chunks using Ollama."""
    if not texts:
        return []

    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("All input texts must be non-empty strings.")

    settings = get_settings()
    client = Client(host=settings.ollama_base_url)

    try:
        response = client.embed(
            model=settings.embedding_model,
            input=texts,
        )
    except Exception as exc:
        raise EmbeddingGenerationError("Failed to generate embeddings using Ollama.") from exc

    embeddings = response.embeddings

    if len(embeddings) != len(texts):
        raise EmbeddingGenerationError(
            "The number of generated embeddings does not match the number of input texts."
        )

    validated_embeddings = []

    for index, embedding in enumerate(embeddings):
        if len(embedding) != EMBEDDING_DIMENSION:
            raise EmbeddingGenerationError(
                f"Embedding {index} has {len(embedding)} dimensions; "
                f"expected {EMBEDDING_DIMENSION}."
            )

        if any(
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            for value in embedding
        ):
            raise EmbeddingGenerationError(f"Embedding {index} contains invalid numeric values.")

        validated_embeddings.append([float(value) for value in embedding])

    return validated_embeddings
