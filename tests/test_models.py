import pytest
from datetime import datetime, timezone
from pydantic import ValidationError

from src.models import (
    EventSeverity,
    FanoutResult,
    FanoutTarget,
    NormalizedEvent,
    RelayResponse,
    WebhookSource,
)


def make_event(**overrides) -> NormalizedEvent:
    defaults = dict(
        event_id="evt-001",
        source=WebhookSource.GITHUB,
        event_type="push",
        severity=EventSeverity.INFO,
        title="Push to org/repo",
        description="3 commits pushed",
        timestamp=datetime.now(timezone.utc),
        raw_payload={"ref": "refs/heads/main"},
    )
    defaults.update(overrides)
    return NormalizedEvent(**defaults)


# --- NormalizedEvent ---

def test_normalized_event_creation():
    event = make_event()
    assert event.event_id == "evt-001"
    assert event.source == WebhookSource.GITHUB
    assert event.event_type == "push"


def test_normalized_event_metadata_defaults_to_empty_dict():
    event = make_event()
    assert event.metadata == {}


def test_normalized_event_metadata_can_be_set():
    event = make_event(metadata={"repo": "org/repo", "commit_count": 3})
    assert event.metadata["repo"] == "org/repo"
    assert event.metadata["commit_count"] == 3


def test_normalized_event_missing_required_field_raises():
    with pytest.raises(ValidationError):
        NormalizedEvent(
            source=WebhookSource.GITHUB,
            event_type="push",
            severity=EventSeverity.INFO,
            title="Missing event_id",
            description="desc",
            timestamp=datetime.now(timezone.utc),
            raw_payload={},
        )


def test_normalized_event_missing_title_raises():
    with pytest.raises(ValidationError):
        NormalizedEvent(
            event_id="x",
            source=WebhookSource.GITHUB,
            event_type="push",
            severity=EventSeverity.INFO,
            description="desc",
            timestamp=datetime.now(timezone.utc),
            raw_payload={},
        )


def test_normalized_event_raw_payload_stored_verbatim():
    payload = {"action": "opened", "number": 42, "nested": {"key": "value"}}
    event = make_event(raw_payload=payload)
    assert event.raw_payload == payload
    assert event.raw_payload["nested"]["key"] == "value"


def test_normalized_event_timestamp_is_datetime():
    event = make_event()
    assert isinstance(event.timestamp, datetime)


def test_normalized_event_event_id_preserved():
    event = make_event(event_id="unique-id-xyz")
    assert event.event_id == "unique-id-xyz"


def test_normalized_event_model_dump_serialization():
    event = make_event()
    data = event.model_dump()
    assert "event_id" in data
    assert "source" in data
    assert "raw_payload" in data
    assert "metadata" in data


# --- WebhookSource ---

def test_webhook_source_github_value():
    assert WebhookSource.GITHUB == "github"


def test_webhook_source_pagerduty_value():
    assert WebhookSource.PAGERDUTY == "pagerduty"


def test_webhook_source_servicenow_value():
    assert WebhookSource.SERVICENOW == "servicenow"


def test_webhook_source_is_str_enum():
    assert isinstance(WebhookSource.GITHUB, str)
    assert WebhookSource.GITHUB == "github"


# --- FanoutTarget ---

def test_fanout_target_slack_value():
    assert FanoutTarget.SLACK == "slack"


def test_fanout_target_postgres_value():
    assert FanoutTarget.POSTGRES == "postgres"


def test_fanout_target_rabbitmq_value():
    assert FanoutTarget.RABBITMQ == "rabbitmq"


# --- EventSeverity ---

def test_event_severity_info_value():
    assert EventSeverity.INFO == "info"


def test_event_severity_warning_value():
    assert EventSeverity.WARNING == "warning"


def test_event_severity_critical_value():
    assert EventSeverity.CRITICAL == "critical"


# --- FanoutResult ---

def test_fanout_result_success_true_no_error():
    result = FanoutResult(target=FanoutTarget.SLACK, success=True)
    assert result.success is True
    assert result.error is None


def test_fanout_result_success_false_with_error():
    result = FanoutResult(target=FanoutTarget.POSTGRES, success=False, error="Connection refused")
    assert result.success is False
    assert result.error == "Connection refused"


def test_fanout_result_target_preserved():
    result = FanoutResult(target=FanoutTarget.RABBITMQ, success=True)
    assert result.target == FanoutTarget.RABBITMQ


# --- RelayResponse ---

def test_relay_response_creation():
    results = [
        FanoutResult(target=FanoutTarget.SLACK, success=True),
        FanoutResult(target=FanoutTarget.POSTGRES, success=False, error="err"),
        FanoutResult(target=FanoutTarget.RABBITMQ, success=True),
    ]
    resp = RelayResponse(
        event_id="evt-001",
        source=WebhookSource.GITHUB,
        fanout_results=results,
        total_success=2,
        total_failure=1,
    )
    assert resp.event_id == "evt-001"
    assert resp.source == WebhookSource.GITHUB


def test_relay_response_total_success_and_failure():
    results = [
        FanoutResult(target=FanoutTarget.SLACK, success=True),
        FanoutResult(target=FanoutTarget.POSTGRES, success=False, error="err"),
        FanoutResult(target=FanoutTarget.RABBITMQ, success=True),
    ]
    resp = RelayResponse(
        event_id="evt-002",
        source=WebhookSource.PAGERDUTY,
        fanout_results=results,
        total_success=2,
        total_failure=1,
    )
    assert resp.total_success == 2
    assert resp.total_failure == 1


def test_relay_response_fanout_results_list():
    results = [
        FanoutResult(target=FanoutTarget.SLACK, success=True),
    ]
    resp = RelayResponse(
        event_id="evt-003",
        source=WebhookSource.SERVICENOW,
        fanout_results=results,
        total_success=1,
        total_failure=0,
    )
    assert len(resp.fanout_results) == 1
    assert resp.fanout_results[0].target == FanoutTarget.SLACK
