import hashlib
import hmac as hmac_lib
import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
from datetime import datetime, timezone

from main import app, get_fanout, get_transformer, get_validator
from src.models import EventSeverity, FanoutResult, FanoutTarget, NormalizedEvent, WebhookSource
from src.validator import SignatureValidationError


GITHUB_SECRET = "test-secret"


def make_github_sig(secret: str, body: bytes) -> str:
    return "sha256=" + hmac_lib.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def sample_event():
    return NormalizedEvent(
        event_id="router-test-id",
        source=WebhookSource.GITHUB,
        event_type="push",
        severity=EventSeverity.INFO,
        title="Test Push",
        description="Test",
        timestamp=datetime.now(timezone.utc),
        raw_payload={},
        metadata={},
    )


@pytest.fixture
def mock_fanout_results():
    return [
        FanoutResult(target=FanoutTarget.SLACK, success=True),
        FanoutResult(target=FanoutTarget.POSTGRES, success=True),
        FanoutResult(target=FanoutTarget.RABBITMQ, success=True),
    ]


@pytest.fixture
def client(sample_event, mock_fanout_results):
    mock_validator = MagicMock()
    mock_validator.validate.return_value = True

    mock_transformer = MagicMock()
    mock_transformer.transform.return_value = sample_event

    mock_fanout = MagicMock()
    mock_fanout.fanout = AsyncMock(return_value=mock_fanout_results)

    app.dependency_overrides[get_validator] = lambda: mock_validator
    app.dependency_overrides[get_transformer] = lambda: mock_transformer
    app.dependency_overrides[get_fanout] = lambda: mock_fanout

    yield TestClient(app), mock_validator, mock_transformer, mock_fanout

    app.dependency_overrides.clear()


# ---- Tests ----

def test_health_returns_200(client):
    test_client, *_ = client
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_post_github_valid_payload_returns_200(client):
    test_client, *_ = client
    body = json.dumps({"action": "push"}).encode()
    resp = test_client.post(
        "/webhook/github",
        content=body,
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 200


def test_post_github_invalid_signature_returns_401(client):
    test_client, mock_validator, _, _ = client
    mock_validator.validate.side_effect = SignatureValidationError("bad sig")
    resp = test_client.post(
        "/webhook/github",
        json={"test": "data"},
        headers={"x-hub-signature-256": "sha256=bad"},
    )
    assert resp.status_code == 401
    mock_validator.validate.side_effect = None


def test_post_pagerduty_valid_returns_200(client):
    test_client, *_ = client
    resp = test_client.post(
        "/webhook/pagerduty",
        json={"messages": []},
        headers={"x-pagerduty-token": "pd-token"},
    )
    assert resp.status_code == 200


def test_post_pagerduty_invalid_token_returns_401(client):
    test_client, mock_validator, _, _ = client
    mock_validator.validate.side_effect = SignatureValidationError("bad pd token")
    resp = test_client.post(
        "/webhook/pagerduty",
        json={"messages": []},
        headers={"x-pagerduty-token": "wrong"},
    )
    assert resp.status_code == 401
    mock_validator.validate.side_effect = None


def test_post_servicenow_valid_returns_200(client):
    test_client, *_ = client
    resp = test_client.post(
        "/webhook/servicenow",
        json={"short_description": "test"},
        headers={"x-servicenow-token": "sn-token"},
    )
    assert resp.status_code == 200


def test_post_servicenow_invalid_token_returns_401(client):
    test_client, mock_validator, _, _ = client
    mock_validator.validate.side_effect = SignatureValidationError("bad sn token")
    resp = test_client.post(
        "/webhook/servicenow",
        json={"short_description": "test"},
        headers={"x-servicenow-token": "wrong"},
    )
    assert resp.status_code == 401
    mock_validator.validate.side_effect = None


def test_post_invalid_source_returns_422(client):
    test_client, *_ = client
    resp = test_client.post("/webhook/invalid_source", json={"test": "data"})
    assert resp.status_code == 422


def test_response_body_contains_event_id(client):
    test_client, *_ = client
    resp = test_client.post("/webhook/github", json={"test": "data"})
    assert resp.status_code == 200
    assert "event_id" in resp.json()
    assert resp.json()["event_id"] == "router-test-id"


def test_response_contains_fanout_results_list(client):
    test_client, *_ = client
    resp = test_client.post("/webhook/github", json={"test": "data"})
    assert resp.status_code == 200
    data = resp.json()
    assert "fanout_results" in data
    assert len(data["fanout_results"]) == 3


def test_response_total_success_when_all_succeed(client):
    test_client, *_ = client
    resp = test_client.post("/webhook/github", json={"test": "data"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_success"] == 3
    assert data["total_failure"] == 0


def test_non_json_body_returns_400(client):
    test_client, *_ = client
    resp = test_client.post(
        "/webhook/github",
        content=b"not-json-at-all",
        headers={"content-type": "text/plain"},
    )
    assert resp.status_code == 400
