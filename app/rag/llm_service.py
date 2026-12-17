from ollama import Client, RequestError, ResponseError

from app.core.config import get_settings


class LLMGenerationError(Exception):
    """Raised when the LLM cannot generate a valid answer."""


def _validate_messages(messages: list[dict[str, str]]) -> None:
    """Validate the message structure before sending it to Ollama."""

    if not isinstance(messages, list) or not messages:
        raise ValueError("Messages must be a non-empty list.")

    valid_roles = {"system", "user", "assistant"}
    has_user_message = False

    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("Each message must be a dictionary.")

        role = message.get("role")
        content = message.get("content")

        if role not in valid_roles:
            raise ValueError(f"Invalid message role: {role}")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message content cannot be empty.")

        if role == "user":
            has_user_message = True

    if not has_user_message:
        raise ValueError("At least one user message is required.")


def generate_answer(messages: list[dict[str, str]]) -> str:
    """Generate an answer using the configured Ollama LLM."""

    _validate_messages(messages)

    settings = get_settings()

    try:
        client = Client(host=settings.ollama_base_url)

        response = client.chat(
            model=settings.llm_model,
            messages=messages,
        )

    except (RequestError, ResponseError) as exc:
        raise LLMGenerationError(f"Failed to generate an answer with Ollama: {exc}") from exc

    raw_answer = response.message.content

    if not isinstance(raw_answer, str) or not raw_answer.strip():
        raise LLMGenerationError("The LLM returned an empty or invalid response.")

    return raw_answer.strip()
