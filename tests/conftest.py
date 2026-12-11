import os

# Explicit development-only opt-in for tests; never use a production key.
os.environ["ENV"] = "development"
os.environ["AI_ALLOW_UNAUTHENTICATED"] = "true"
os.environ["AI_SERVICE_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient
from services.main import app

@pytest.fixture(scope="module")
def client():
    """Provides a TestClient instance to test the API endpoints."""
    with TestClient(app) as c:
        yield c
