from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import routes
from app.core.security import create_access_token, hash_password
from app.db.models import Organization, Role, User
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def create_test_user(
    db_session: Session,
    organization_id: int,
    email: str = "test@fincore.local",
    role_name: str = "Employee",
    is_active: bool = True,
    password: str = "TestPassword123!",
    full_name: str = "Test User",
) -> User:
    role = db_session.scalar(select(Role).where(Role.name == role_name))

    if role is None:
        role = Role(name=role_name)
        db_session.add(role)
        db_session.flush()

    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role_id=role.id,
        organization_id=organization_id,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.flush()

    return user


def test_login_returns_access_token(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
) -> None:
    create_test_user(
        db_session,
        organization_id=test_organization.id,
    )

    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "test@fincore.local",
            "password": "TestPassword123!",
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_rejects_incorrect_password(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
) -> None:
    create_test_user(
        db_session,
        organization_id=test_organization.id,
    )

    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "test@fincore.local",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401


def test_ask_rejects_unauthenticated_request(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/ask",
        json={"question": "What is the credit policy?"},
    )

    assert response.status_code == 401


def test_ask_rejects_invalid_token(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/ask",
        json={"question": "What is the credit policy?"},
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_ask_uses_authenticated_user_role(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = create_test_user(
        db_session,
        organization_id=test_organization.id,
        role_name="Risk Analyst",
    )
    access_token = create_access_token(user.id)

    mock_result = type(
        "MockRAGResponse",
        (),
        {
            "answer": "The bank evaluates credit risk. [S1]",
            "sources": [
                type(
                    "MockSource",
                    (),
                    {
                        "source_id": "S1",
                        "document_title": "Credit Policy",
                        "page_number": 3,
                    },
                )()
            ],
        },
    )()

    rag_call = {}

    def mock_answer_question(**kwargs):
        rag_call.update(kwargs)
        return mock_result

    monkeypatch.setattr(routes, "generate_rag_answer", mock_answer_question)

    response = client.post(
        "/api/v1/ask",
        json={"question": "What is the credit policy?"},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "The bank evaluates credit risk. [S1]"
    assert response.json()["sources"] == [
        {
            "source_id": "S1",
            "document_title": "Credit Policy",
            "page_number": 3,
        }
    ]

    assert rag_call["user_role"] == "Risk Analyst"
    assert rag_call["organization_id"] == test_organization.id
    assert rag_call["db"] is db_session
    assert rag_call["question"] == "What is the credit policy?"


def test_ask_rejects_inactive_user(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
) -> None:
    user = create_test_user(
        db_session,
        organization_id=test_organization.id,
        email="inactive@fincore.local",
        is_active=False,
    )
    access_token = create_access_token(user.id)

    response = client.post(
        "/api/v1/ask",
        json={"question": "What is the credit policy?"},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 401


def test_upload_document_succeeds_for_admin(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    admin = create_test_user(
        db_session,
        organization_id=test_organization.id,
        email="admin@fincore.local",
        role_name="Admin",
    )
    create_test_user(
        db_session,
        organization_id=test_organization.id,
        email="employee@fincore.local",
        role_name="Employee",
    )

    access_token = create_access_token(admin.id)

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(
            documents_storage_path=tmp_path,
            max_upload_size_bytes=10 * 1024 * 1024,
        ),
    )

    def mock_ingest_pdf(**kwargs):
        assert kwargs["title"] == "Credit Risk Policy"
        assert kwargs["category"] == "Risk Management"
        assert kwargs["allowed_roles"] == ["Employee"]
        assert kwargs["organization_id"] == test_organization.id
        assert kwargs["original_filename"] == "credit_policy.pdf"
        assert kwargs["pdf_path"].is_file()

        return SimpleNamespace(
            id=1,
            title="Credit Risk Policy",
            filename="credit_policy.pdf",
            category="Risk Management",
            allowed_roles=["Employee"],
            status="ready",
        )

    monkeypatch.setattr(routes, "ingest_pdf", mock_ingest_pdf)

    response = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {access_token}"},
        files={
            "file": (
                "credit_policy.pdf",
                b"%PDF-1.4 test PDF content",
                "application/pdf",
            )
        },
        data={
            "title": "Credit Risk Policy",
            "category": "Risk Management",
            "allowed_roles": "Employee",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "title": "Credit Risk Policy",
        "filename": "credit_policy.pdf",
        "category": "Risk Management",
        "allowed_roles": ["Employee"],
        "status": "ready",
    }

    uploaded_files = list(tmp_path.rglob("*.pdf"))
    assert len(uploaded_files) == 1
    assert uploaded_files[0].parent.name == str(test_organization.id)


@pytest.mark.parametrize("role_name", ["Employee", "Risk Analyst"])
def test_upload_document_rejects_non_admin_users(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
    role_name: str,
) -> None:
    user = create_test_user(
        db_session,
        organization_id=test_organization.id,
        email=f"{role_name.lower().replace(' ', '.')}@fincore.local",
        role_name=role_name,
    )
    access_token = create_access_token(user.id)

    response = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {access_token}"},
        files={
            "file": (
                "document.pdf",
                b"%PDF-1.4 test PDF content",
                "application/pdf",
            )
        },
        data={
            "title": "Test Document",
            "category": "Testing",
            "allowed_roles": "Employee",
        },
    )

    assert response.status_code == 403


def test_upload_document_rejects_unauthenticated_request(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "document.pdf",
                b"%PDF-1.4 test PDF content",
                "application/pdf",
            )
        },
        data={
            "title": "Test Document",
            "category": "Testing",
            "allowed_roles": "Employee",
        },
    )

    assert response.status_code == 401


def test_upload_document_rejects_invalid_pdf(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    admin = create_test_user(
        db_session,
        organization_id=test_organization.id,
        role_name="Admin",
    )
    access_token = create_access_token(admin.id)

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(
            documents_storage_path=tmp_path,
            max_upload_size_bytes=10 * 1024 * 1024,
        ),
    )

    response = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {access_token}"},
        files={
            "file": (
                "document.pdf",
                b"This is not a PDF file.",
                "application/pdf",
            )
        },
        data={
            "title": "Test Document",
            "category": "Testing",
            "allowed_roles": "Employee",
        },
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_upload_document_rejects_oversized_file(
    client: TestClient,
    db_session: Session,
    test_organization: Organization,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    admin = create_test_user(
        db_session,
        organization_id=test_organization.id,
        role_name="Admin",
    )

    employee_role = db_session.scalar(select(Role).where(Role.name == "Employee"))

    if employee_role is None:
        db_session.add(Role(name="Employee"))
        db_session.flush()

    access_token = create_access_token(admin.id)

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(
            documents_storage_path=tmp_path,
            max_upload_size_bytes=10,
        ),
    )

    response = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {access_token}"},
        files={
            "file": (
                "document.pdf",
                b"%PDF-1.4 content larger than limit",
                "application/pdf",
            )
        },
        data={
            "title": "Credit Risk Policy",
            "category": "Risk Management",
            "allowed_roles": "Employee",
        },
    )

    assert response.status_code == 413
    organization_path = tmp_path / str(test_organization.id)
    assert organization_path.exists()
    assert list(organization_path.iterdir()) == []
