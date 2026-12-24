from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    organization_id: int
    must_change_password: bool


class CompanyRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_name: str = Field(min_length=2, max_length=255)
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("organization_name", "full_name")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 2:
            raise ValueError("This field must contain at least 2 characters.")

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()

        if not value or "@" not in value:
            raise ValueError("A valid email address is required.")

        local_part, separator, domain = value.partition("@")

        if (
            not separator
            or not local_part
            or not domain
            or "." not in domain
            or any(character.isspace() for character in value)
        ):
            raise ValueError("A valid email address is required.")

        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot contain only whitespace.")

        return value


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


class UserCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=3, max_length=255)
    role: Literal["Employee", "Risk Analyst"]

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 characters.")

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()

        if not value or "@" not in value:
            raise ValueError("A valid email address is required.")

        local_part, separator, domain = value.partition("@")

        if (
            not separator
            or not local_part
            or not domain
            or "." not in domain
            or any(character.isspace() for character in value)
        ):
            raise ValueError("A valid email address is required.")

        return value


class UserRoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["Employee", "Risk Analyst"]


class UserStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class TemporaryPasswordResponse(BaseModel):
    user_id: int
    email: str
    temporary_password: str
    must_change_password: bool = True


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("current_password", "new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot contain only whitespace.")

        return value
