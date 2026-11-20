"""Test configuration and fixtures for NAC."""
import os
import shutil
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import app.models  # Ensures all ORM models are registered with Base
from app.db.base import Base
from app.db.database import get_db
from app.core.config import settings
from app.main import app

# In-memory SQLite database for test isolation
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_storage():
    """Use a temporary storage directory for tests to keep test runs clean."""
    test_storage = tempfile.mkdtemp(prefix="nac_test_storage_")
    orig_storage = settings.STORAGE_DIR
    settings.STORAGE_DIR = test_storage
    yield test_storage
    settings.STORAGE_DIR = orig_storage
    shutil.rmtree(test_storage, ignore_errors=True)


@pytest.fixture()
def db_session():
    """Provides a fresh database session per test function with rollback."""
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db_session):
    """Provides a FastAPI TestClient configured to use the isolated test database."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
