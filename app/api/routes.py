import logging
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_authenticated_user,
    get_current_admin,
    get_current_user,
)
from app.api.schemas import (
    AskRequest,
    AskResponse,
    ChangePasswordRequest,
    CompanyRegistrationRequest,
    DocumentResponse,
    SourceResponse,
    TemporaryPasswordResponse,
    TokenResponse,
    UploadResponse,
    UserCreateRequest,
    UserResponse,
    UserRoleUpdateRequest,
    UserStatusUpdateRequest,
)
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import Document, LoginEvent, Organization, Role, User
from app.db.session import get_db
from app.ingestion.service import (
    DocumentAlreadyExistsError,
    EmptyPDFError,
    ingest_pdf,
)
from app.rag.service import answer_question as generate_rag_answer

logger = logging.getLogger(__name__)
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_ATTEMPT_WINDOW_MINUTES = 15


def record_login_event(
    db: Session,
    email: str,
    successful: bool,
    user_id: int | None = None,
) -> None:
    """Record a successful or failed login attempt."""

    event = LoginEvent(
        user_id=user_id,
        email=email,
        successful=successful,
    )

    try:
        db.add(event)
        db.commit()

    except Exception:
        db.rollback()
        raise


router = APIRouter(prefix="/api/v1")


def remove_uploaded_file(file_path: Path) -> None:
    """Remove an uploaded file and log failures without masking other errors."""

    try:
        file_path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Failed to remove uploaded file: %s", file_path)


def lock_organization(db: Session, organization_id: int) -> None:
    """Lock an organization row while changing its admin membership."""

    organization = db.scalar(
        select(Organization).where(Organization.id == organization_id).with_for_update()
    )

    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )


def ensure_another_active_admin_exists(
    db: Session,
    organization_id: int,
    excluded_user_id: int,
) -> None:
    """Ensure that at least one other active Admin remains in the organization."""

    active_admin_count = db.scalar(
        select(func.count(User.id))
        .join(Role, User.role_id == Role.id)
        .where(
            User.organization_id == organization_id,
            User.is_active.is_(True),
            Role.name == "Admin",
            User.id != excluded_user_id,
        )
    )

    if active_admin_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The organization must have at least one active Admin.",
        )


@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_company(
    request: CompanyRegistrationRequest,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Register a company and create its first Admin user."""

    settings = get_settings()

    if not settings.allow_company_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company registration is currently disabled.",
        )

    existing_user = db.scalar(select(User.id).where(User.email == request.email))

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    existing_organization = db.scalar(
        select(Organization.id).where(
            func.lower(Organization.name) == request.organization_name.lower()
        )
    )

    if existing_organization is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this name already exists.",
        )

    admin_role = db.scalar(select(Role).where(Role.name == "Admin"))

    if admin_role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Administrator role is not configured.",
        )

    organization = Organization(name=request.organization_name)

    try:
        db.add(organization)
        db.flush()

        user = User(
            organization_id=organization.id,
            full_name=request.full_name,
            email=request.email,
            password_hash=hash_password(request.password),
            role_id=admin_role.id,
            is_active=True,
            must_change_password=False,
        )

        db.add(user)
        db.flush()
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization or account with these details already exists.",
        ) from None

    except Exception:
        db.rollback()
        raise

    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role="Admin",
        organization_id=organization.id,
        must_change_password=user.must_change_password,
    )


@router.post("/auth/login", response_model=TokenResponse)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Authenticate a user and enforce login attempt limits."""

    email = form_data.username.strip().lower()

    cutoff_time = datetime.now(UTC) - timedelta(minutes=LOGIN_ATTEMPT_WINDOW_MINUTES)

    failed_attempts = db.scalar(
        select(func.count(LoginEvent.id)).where(
            LoginEvent.email == email,
            LoginEvent.successful.is_(False),
            LoginEvent.attempted_at >= cutoff_time,
        )
    )

    if failed_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again later.",
        )

    user = db.scalar(select(User).where(User.email == email))

    if (
        user is None
        or not user.is_active
        or not verify_password(form_data.password, user.password_hash)
    ):
        record_login_event(
            db=db,
            email=email,
            successful=False,
            user_id=user.id if user is not None else None,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(user.id)

    record_login_event(
        db=db,
        email=email,
        successful=True,
        user_id=user.id,
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )


@router.post("/auth/change-password", response_model=UserResponse)
def change_password(
    request: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_authenticated_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Change the authenticated user's password."""

    if not verify_password(
        request.current_password,
        current_user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    if request.current_password == request.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password.",
        )

    current_user.password_hash = hash_password(request.new_password)
    current_user.must_change_password = False

    try:
        db.commit()
        db.refresh(current_user)

    except Exception:
        db.rollback()
        raise

    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role.name,
        organization_id=current_user.organization_id,
        must_change_password=current_user.must_change_password,
    )


@router.get("/auth/me", response_model=UserResponse)
def get_me(
    current_user: Annotated[User, Depends(get_authenticated_user)],
) -> UserResponse:
    """Return information about the authenticated user."""

    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role.name,
        organization_id=current_user.organization_id,
        must_change_password=current_user.must_change_password,
    )


# -------------------------------------------------------------------
# User management
# -------------------------------------------------------------------


@router.get("/users", response_model=list[UserResponse])
def list_users(
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[UserResponse]:
    """Return users belonging to the authenticated admin's organization."""

    users = db.scalars(
        select(User).where(User.organization_id == current_user.organization_id).order_by(User.id)
    ).all()

    return [
        UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role.name,
            organization_id=user.organization_id,
            must_change_password=user.must_change_password,
        )
        for user in users
    ]


@router.post(
    "/users",
    response_model=TemporaryPasswordResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user(
    request: UserCreateRequest,
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> TemporaryPasswordResponse:
    """Create an Employee or Risk Analyst account."""

    existing_user = db.scalar(select(User.id).where(User.email == request.email))

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = db.scalar(select(Role).where(Role.name == request.role))

    if role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Requested role is not configured.",
        )

    temporary_password = secrets.token_urlsafe(18)

    user = User(
        organization_id=current_user.organization_id,
        full_name=request.full_name,
        email=request.email,
        password_hash=hash_password(temporary_password),
        role_id=role.id,
        is_active=True,
        must_change_password=True,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None

    except Exception:
        db.rollback()
        raise

    return TemporaryPasswordResponse(
        user_id=user.id,
        email=user.email,
        temporary_password=temporary_password,
        must_change_password=True,
    )


@router.patch("/users/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: int,
    request: UserRoleUpdateRequest,
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Change a user's role within the authenticated admin's organization."""

    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot change your own role.",
        )

    lock_organization(db, current_user.organization_id)

    user = db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.organization_id == current_user.organization_id,
        )
        .with_for_update()
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if user.role.name == "Admin" and user.is_active:
        ensure_another_active_admin_exists(
            db=db,
            organization_id=current_user.organization_id,
            excluded_user_id=user.id,
        )

    new_role = db.scalar(select(Role).where(Role.name == request.role))

    if new_role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Requested role is not configured.",
        )

    user.role_id = new_role.id

    try:
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise

    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name,
        organization_id=user.organization_id,
        must_change_password=user.must_change_password,
    )


@router.patch("/users/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: int,
    request: UserStatusUpdateRequest,
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Activate or deactivate a user in the authenticated admin's organization."""

    if user_id == current_user.id and not request.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot deactivate your own account.",
        )

    lock_organization(db, current_user.organization_id)

    user = db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.organization_id == current_user.organization_id,
        )
        .with_for_update()
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if not request.is_active and user.is_active and user.role.name == "Admin":
        ensure_another_active_admin_exists(
            db=db,
            organization_id=current_user.organization_id,
            excluded_user_id=user.id,
        )

    user.is_active = request.is_active

    try:
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise

    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name,
        organization_id=user.organization_id,
        must_change_password=user.must_change_password,
    )


@router.post(
    "/users/{user_id}/reset-password",
    response_model=TemporaryPasswordResponse,
)
def reset_user_password(
    user_id: int,
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> TemporaryPasswordResponse:
    """Generate a temporary password for a user in the same organization."""

    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == current_user.organization_id,
        )
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    temporary_password = secrets.token_urlsafe(18)

    user.password_hash = hash_password(temporary_password)
    user.must_change_password = True

    try:
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise

    return TemporaryPasswordResponse(
        user_id=user.id,
        email=user.email,
        temporary_password=temporary_password,
        must_change_password=True,
    )


# -------------------------------------------------------------------
# RAG endpoint
# -------------------------------------------------------------------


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


# -------------------------------------------------------------------
# Document management
# -------------------------------------------------------------------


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

    title = title.strip()
    category = category.strip()

    if not title:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document title cannot be empty.",
        )

    if not category:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document category cannot be empty.",
        )

    document_count = db.scalar(
        select(func.count(Document.id)).where(
            Document.organization_id == current_user.organization_id
        )
    )

    if document_count >= settings.max_documents_per_organization:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your organization has reached its document limit.",
        )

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
            title=title,
            category=category,
            allowed_roles=roles,
            organization_id=current_user.organization_id,
            original_filename=file.filename,
        )

    except DocumentAlreadyExistsError:
        db.rollback()
        remove_uploaded_file(saved_path)

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This document has already been uploaded.",
        ) from None

    except EmptyPDFError:
        db.rollback()
        remove_uploaded_file(saved_path)

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The PDF contains no extractable text.",
        ) from None

    except Exception:
        db.rollback()
        remove_uploaded_file(saved_path)
        raise

    return UploadResponse(
        id=document.id,
        title=document.title,
        filename=document.filename,
        category=document.category,
        allowed_roles=document.allowed_roles,
        status=document.status,
    )


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DocumentResponse]:
    """Return documents belonging to the authenticated admin's organization."""

    statement = (
        select(Document)
        .where(Document.organization_id == current_user.organization_id)
        .order_by(Document.uploaded_at.desc())
    )

    documents = db.scalars(statement).all()

    return [
        DocumentResponse(
            id=document.id,
            title=document.title,
            filename=document.filename,
            category=document.category,
            allowed_roles=document.allowed_roles,
            status=document.status,
            uploaded_at=document.uploaded_at,
        )
        for document in documents
    ]


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_document(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Delete a document belonging to the authenticated admin's organization."""

    statement = select(Document).where(
        Document.id == document_id,
        Document.organization_id == current_user.organization_id,
    )

    document = db.scalar(statement)

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    storage_path = Path(document.storage_path)

    db.delete(document)
    db.commit()

    remove_uploaded_file(storage_path)

    return Response(status_code=status.HTTP_204_NO_CONTENT)
