from types import SimpleNamespace

from app.retrieval.context_builder import build_context


def create_retrieved_chunk(
    title: str,
    page_number: int,
    content: str,
    score: float,
):
    document = SimpleNamespace(title=title)
    chunk = SimpleNamespace(
        document=document,
        page_number=page_number,
        content=content,
    )
    return chunk, score


def test_build_context_with_multiple_chunks():
    retrieved_chunks = [
        create_retrieved_chunk(
            "Credit Risk Policy",
            4,
            "The bank evaluates credit risk.",
            0.032,
        ),
        create_retrieved_chunk(
            "Loan Policy",
            7,
            "Loan applications require approval.",
            0.028,
        ),
    ]

    result = build_context(retrieved_chunks)

    assert len(result.sources) == 2
    assert result.sources[0].source_id == "S1"
    assert result.sources[0].document_title == "Credit Risk Policy"
    assert result.sources[0].page_number == 4
    assert result.sources[1].source_id == "S2"
    assert result.sources[1].document_title == "Loan Policy"
    assert result.sources[1].page_number == 7

    assert "[S1]" in result.context_text
    assert "[S2]" in result.context_text
    assert "The bank evaluates credit risk." in result.context_text
    assert "Loan applications require approval." in result.context_text


def test_build_context_with_empty_results():
    result = build_context([])

    assert result.context_text == ""
    assert result.sources == ()


def test_build_context_preserves_retrieval_scores():
    retrieved_chunks = [
        create_retrieved_chunk(
            "Credit Risk Policy",
            4,
            "Credit risk content.",
            0.032,
        )
    ]

    result = build_context(retrieved_chunks)

    assert result.sources[0].retrieval_score == 0.032


def test_build_context_does_not_include_scores_in_context_text():
    retrieved_chunks = [
        create_retrieved_chunk(
            "Credit Risk Policy",
            4,
            "Credit risk content.",
            0.032,
        )
    ]

    result = build_context(retrieved_chunks)

    assert "0.032" not in result.context_text
