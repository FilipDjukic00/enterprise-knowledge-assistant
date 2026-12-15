from dataclasses import dataclass

from app.ingestion.pdf_loader import ExtractedPage


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    page_number: int
    content: str


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size.")

    text = text.strip()

    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start, end)

            if boundary > start + chunk_size // 2:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        next_start = end - overlap

        next_space = text.find(" ", next_start, end)

        if next_space != -1:
            next_start = next_space + 1

        if next_start <= start:
            next_start = end

        start = next_start

    return chunks


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[TextChunk]:
    chunks = []

    for page in pages:
        page_chunks = chunk_text(
            text=page.text,
            chunk_size=chunk_size,
            overlap=overlap,
        )

        for content in page_chunks:
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    page_number=page.page_number,
                    content=content,
                )
            )

    return chunks
