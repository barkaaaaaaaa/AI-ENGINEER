import os

# Must be set before any `app.*` module is imported anywhere in the test run,
# so app.core.config picks up test-specific values instead of a real .env.
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")
os.environ["DATABASE_URL"] = "sqlite:///./test_chat_sessions.db"

import pytest
from fastapi.testclient import TestClient

from app.db.database import Base, engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def _test_database():
    """Isolated SQLite file for the test run only - never touches the real chat.db."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    try:
        os.remove("test_chat_sessions.db")
    except OSError:
        pass


@pytest.fixture
def client():
    return TestClient(app)
