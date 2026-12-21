from collections.abc import Generator

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.models import Organization
from app.db.session import get_engine


def ensure_test_database() -> None:
    """Create the test database if it does not already exist."""
    configured_url = get_engine().url
    admin_url = configured_url.set(database="postgres")

    admin_engine = create_engine(admin_url, pool_pre_ping=True)

    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            database_exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = 'knowledge_test_db'")
            )

            if not database_exists:
                connection.execute(text("CREATE DATABASE knowledge_test_db"))
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session")
def postgres_engine() -> Generator[Engine, None, None]:
    ensure_test_database()

    test_database_url = get_engine().url.set(database="knowledge_test_db")
    engine = create_engine(test_database_url, pool_pre_ping=True)

    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=engine)

    yield engine

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def db_session(postgres_engine: Engine) -> Generator[Session, None, None]:
    connection = postgres_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def test_organization(db_session: Session) -> Organization:
    organization = Organization(name="Test Organization")
    db_session.add(organization)
    db_session.flush()

    return organization
