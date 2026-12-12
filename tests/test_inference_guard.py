from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from models.schemas import PRSummary
from services.api.v1.endpoints.summarize import get_diff_summary_service
from services.core.config import settings
from services.core.inference_guard import check_service_configuration
from services.main import app


@pytest.fixture
def guarded_client(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "AI_SERVICE_API_KEY", "test-service-secret")
    monkeypatch.setattr(settings, "AI_ALLOW_UNAUTHENTICATED", False)
    service = AsyncMock()
    service.summarize_diff.return_value = PRSummary(summary="ok", key_changes=[], review_focus=[])
    app.dependency_overrides[get_diff_summary_service] = lambda: service
    try:
        with TestClient(app) as client:
            yield client, service
    finally:
        app.dependency_overrides.pop(get_diff_summary_service, None)


@pytest.mark.parametrize("header", [None, "Bearer wrong", "Basic test-service-secret", "Bearer", ""])
def test_missing_or_invalid_credentials_rejected(guarded_client, header, caplog):
    client, service = guarded_client
    headers = {"Authorization": header} if header is not None else {}
    response = client.post("/v1/summarize-diff", json={"diff": "change"}, headers=headers)
    assert response.status_code == 401
    service.summarize_diff.assert_not_called()
    assert "test-service-secret" not in caplog.text + response.text


def test_correct_credentials_and_public_probes(guarded_client):
    client, service = guarded_client
    assert client.get("/v1/health").status_code == 200
    assert client.get("/v1/ready").status_code == 200
    response = client.post("/v1/summarize-diff", json={"diff": "change"}, headers={"Authorization": "Bearer test-service-secret"})
    assert response.status_code == 200
    service.summarize_diff.assert_awaited_once()


def test_body_limit_blocks_provider(guarded_client, monkeypatch):
    client, service = guarded_client
    monkeypatch.setattr(settings, "MAX_INFERENCE_BODY_BYTES", 1024)
    headers = {"Authorization": "Bearer test-service-secret"}
    assert client.post("/v1/summarize-diff", json={"diff": "x" * 2048}, headers=headers).status_code == 413
    assert client.post("/v1/summarize-diff", content=iter([b"x" * 600, b"x" * 600]), headers=headers).status_code == 413
    service.summarize_diff.assert_not_called()


@pytest.fixture(params=["/ai", "/v1"])
def mounted_client(guarded_client, request):
    _, service = guarded_client
    parent = FastAPI()
    parent.mount(request.param, app)
    with TestClient(parent) as client:
        yield client, service, request.param


@pytest.mark.parametrize("header", [None, "Bearer wrong"])
def test_mounted_inference_rejects_invalid_credentials(mounted_client, header):
    client, service, prefix = mounted_client
    headers = {"Authorization": header} if header is not None else {}
    response = client.post(prefix + "/v1/summarize-diff", json={"diff": "change"}, headers=headers)
    assert response.status_code == 401
    service.summarize_diff.assert_not_called()


def test_mounted_body_limit_blocks_provider(mounted_client, monkeypatch):
    client, service, prefix = mounted_client
    monkeypatch.setattr(settings, "MAX_INFERENCE_BODY_BYTES", 1024)
    response = client.post(prefix + "/v1/summarize-diff", json={"diff": "x" * 2048},
                           headers={"Authorization": "Bearer test-service-secret"})
    assert response.status_code == 413
    service.summarize_diff.assert_not_called()


def test_mounted_valid_request_and_public_probes(mounted_client):
    client, service, prefix = mounted_client
    assert client.get(prefix + "/v1/health").status_code == 200
    assert client.get(prefix + "/v1/ready").status_code == 200
    response = client.post(prefix + "/v1/summarize-diff", json={"diff": "change"},
                           headers={"Authorization": "Bearer test-service-secret"})
    assert response.status_code == 200
    service.summarize_diff.assert_awaited_once()


def test_root_path_is_removed_only_at_a_segment_boundary(guarded_client):
    _, service = guarded_client
    with TestClient(app, root_path="/v") as client:
        response = client.post("/v1/summarize-diff", json={"diff": "change"})
    assert response.status_code == 401
    service.summarize_diff.assert_not_called()


def test_production_requires_separate_service_key(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "AI_ALLOW_UNAUTHENTICATED", True)
    monkeypatch.setattr(settings, "AI_SERVICE_API_KEY", "")
    with pytest.raises(RuntimeError, match="authentication"):
        check_service_configuration()
    monkeypatch.setattr(settings, "AI_SERVICE_API_KEY", "same-key")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "same-key")
    with pytest.raises(RuntimeError, match="must differ"):
        check_service_configuration()
