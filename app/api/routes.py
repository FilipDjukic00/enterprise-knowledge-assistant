from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.schemas import AskRequest, AskResponse, SourceResponse, TokenResponse
from app.core.security import create_access_token, verify_password
from app.db.models import User
from app.db.session import get_db
from app.rag.service import answer_question as generate_rag_answer

router = APIRouter(prefix="/api/v1")


@router.post("/auth/login", response_model=TokenResponse)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Authenticate a user and return an access token."""

    statement = select(User).where(User.email == form_data.username)
    user = db.scalar(statement)

    if (
        user is None
        or not user.is_active
        or not verify_password(form_data.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(user.id)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )


@router.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> AskResponse:
    """Answer a question using documents available to the authenticated user."""

    result = generate_rag_answer(
        db=db,
        question=request.question,
        user_role=current_user.role.name,
    )

    return AskResponse(
        answer=result.answer,
        sources=[
            SourceResponse(
                source_id=source.source_id,
                document_title=source.document_title,
                page_number=source.page_number,
            )
            for source in result.sources
        ],
    )
