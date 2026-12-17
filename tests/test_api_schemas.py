import pytest
from pydantic import ValidationError

from app.api.schemas import AskRequest, AskResponse, SourceResponse


def test_ask_request_accepts_valid_question():
    request = AskRequest(question="What is the credit policy?")

    assert request.question == "What is the credit policy?"


def test_ask_request_strips_whitespace():
    request = AskRequest(question="  What is the credit policy?  ")

    assert request.question == "What is the credit policy?"


def test_ask_request_rejects_empty_question():
    with pytest.raises(ValidationError):
        AskRequest(question="")


def test_ask_request_rejects_whitespace_question():
    with pytest.raises(ValidationError):
        AskRequest(question="   ")


def test_ask_request_rejects_question_over_max_length():
    with pytest.raises(ValidationError):
        AskRequest(question="a" * 2001)


def test_source_response_contains_source_metadata():
    source = SourceResponse(
        source_id="S1",
        document_title="Credit Risk Assessment Policy",
        page_number=1,
    )

    assert source.source_id == "S1"
    assert source.document_title == "Credit Risk Assessment Policy"
    assert source.page_number == 1


def test_ask_response_contains_answer_and_sources():
    response = AskResponse(
        answer="The bank evaluates credit risk.",
        sources=[
            SourceResponse(
                source_id="S1",
                document_title="Credit Risk Assessment Policy",
                page_number=1,
            )
        ],
    )

    assert response.answer == "The bank evaluates credit risk."
    assert len(response.sources) == 1
    assert response.sources[0].source_id == "S1"


def test_ask_response_accepts_empty_sources():
    response = AskResponse(
        answer="There is insufficient information.",
        sources=[],
    )

    assert response.sources == []
