from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AskRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=2000,
        description="Question to ask the knowledge assistant.",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value


class SourceResponse(BaseModel):
    source_id: str
    document_title: str
    page_number: int


class AskResponse(BaseModel):
    answer: str
    sources: list[SourceResponse]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UploadResponse(BaseModel):
    id: int
    title: str
    filename: str
    category: str
    allowed_roles: list[str]
    status: str


class DocumentResponse(BaseModel):
    id: int
    title: str
    filename: str
    category: str
    allowed_roles: list[str]
    status: str
    uploaded_at: datetime
