import pytest

from app.ingestion.chunker import chunk_pages, chunk_text
from app.ingestion.pdf_loader import ExtractedPage


def test_chunk_text_returns_single_chunk_for_short_text():
    text = "This is a short document."

    chunks = chunk_text(text)

    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_text_splits_long_text_with_overlap():
    text = "abcdefghijklmnopqrstuvwxyz" * 4

    chunks = chunk_text(
        text=text,
        chunk_size=30,
        overlap=5,
    )

    assert len(chunks) > 1
    assert chunks[0][-5:] == chunks[1][:5]


def test_chunk_text_returns_empty_list_for_empty_text():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunk_text_rejects_invalid_parameters():
    with pytest.raises(ValueError):
        chunk_text("Some text", chunk_size=0)

    with pytest.raises(ValueError):
        chunk_text("Some text", chunk_size=100, overlap=100)


def test_chunk_pages_preserves_page_numbers_and_indexes():
    pages = [
        ExtractedPage(page_number=1, text="A" * 20),
        ExtractedPage(page_number=2, text="B" * 20),
    ]

    chunks = chunk_pages(
        pages=pages,
        chunk_size=10,
        overlap=0,
    )

    assert len(chunks) == 4
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2, 3]
    assert [chunk.page_number for chunk in chunks] == [1, 1, 2, 2]
