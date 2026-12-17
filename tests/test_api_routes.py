from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import routes
from app.core.security import create_access_token, hash_password
from app.db.models import Role, User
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
    email: str = "test@fincore.local",
    role_name: str = "Employee",
    is_active: bool = True,
    password: str = "TestPassword123!",
) -> User:
    role = db_session.scalar(select(Role).where(Role.name == role_name))

    if role is None:
        role = Role(name=role_name)
        db_session.add(role)
        db_session.flush()

    user = User(
        email=email,
        password_hash=hash_password(password),
        role_id=role.id,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.flush()

    return user


def test_login_returns_access_token(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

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
) -> None:
    create_test_user(db_session)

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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = create_test_user(
        db_session,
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
    assert rag_call["db"] is db_session
    assert rag_call["question"] == "What is the credit policy?"


def test_ask_rejects_inactive_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = create_test_user(
        db_session,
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
