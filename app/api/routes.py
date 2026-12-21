from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_admin, get_current_user
from app.api.schemas import (
    AskRequest,
    AskResponse,
    SourceResponse,
    TokenResponse,
    UploadResponse,
)
from app.core.config import get_settings
from app.core.security import create_access_token, verify_password
from app.db.models import Role, User
from app.db.session import get_db
from app.ingestion.service import (
    DocumentAlreadyExistsError,
    EmptyPDFError,
    ingest_pdf,
)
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
        organization_id=current_user.organization_id,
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


@router.post(
    "/documents/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1, max_length=255)],
    category: Annotated[str, Form(min_length=1, max_length=100)],
    allowed_roles: Annotated[list[str], Form()],
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> UploadResponse:
    """Upload and ingest a PDF document. Admin access is required."""

    settings = get_settings()

    if not file.filename or Path(file.filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are allowed.",
        )

    roles = list(dict.fromkeys(role.strip() for role in allowed_roles if role.strip()))

    if not roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one allowed role must be specified.",
        )

    existing_roles = set(db.scalars(select(Role.name).where(Role.name.in_(roles))).all())

    unknown_roles = set(roles) - existing_roles

    if unknown_roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown roles: {', '.join(sorted(unknown_roles))}.",
        )

    storage_path = settings.documents_storage_path / str(current_user.organization_id)
    storage_path.mkdir(parents=True, exist_ok=True)

    saved_path = storage_path / f"{uuid4().hex}.pdf"
    total_size = 0
    first_chunk = True

    try:
        with saved_path.open("wb") as destination:
            while True:
                chunk = file.file.read(64 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > settings.max_upload_size_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail="The uploaded file exceeds the maximum allowed size.",
                    )

                if first_chunk:
                    first_chunk = False

                    if not chunk.startswith(b"%PDF-"):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="The uploaded file is not a valid PDF.",
                        )

                destination.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded file is empty.",
            )

        document = ingest_pdf(
            db=db,
            pdf_path=saved_path,
            title=title.strip(),
            category=category.strip(),
            allowed_roles=roles,
            organization_id=current_user.organization_id,
            original_filename=file.filename,
        )

    except DocumentAlreadyExistsError:
        saved_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This document has already been uploaded.",
        ) from None

    except EmptyPDFError:
        saved_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The PDF contains no extractable text.",
        ) from None

    except Exception:
        saved_path.unlink(missing_ok=True)
        raise

    return UploadResponse(
        id=document.id,
        title=document.title,
        filename=document.filename,
        category=document.category,
        allowed_roles=document.allowed_roles,
        status=document.status,
    )
