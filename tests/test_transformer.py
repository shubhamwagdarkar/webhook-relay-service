import re
import pytest
from datetime import datetime

from src.models import EventSeverity, NormalizedEvent, WebhookSource
from src.transformer import TransformError, WebhookTransformer


UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


@pytest.fixture
def transformer():
    return WebhookTransformer()


# ---- GitHub PR ----

def make_pr_payload(action: str = "opened") -> dict:
    return {
        "action": action,
        "repository": {"full_name": "org/repo"},
        "pull_request": {
            "number": 42,
            "title": "Add feature X",
            "user": {"login": "alice"},
        },
    }


def test_transform_github_pr_opened(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_pr_payload("opened"))
    assert event.source == WebhookSource.GITHUB
    assert event.event_type == "pull_request.opened"


def test_transform_github_pr_closed(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_pr_payload("closed"))
    assert event.event_type == "pull_request.closed"


def test_transform_github_pr_includes_author(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_pr_payload("opened"))
    assert event.metadata["author"] == "alice"


def test_transform_github_pr_includes_repo(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_pr_payload("opened"))
    assert event.metadata["repo"] == "org/repo"


def test_transform_github_pr_includes_pr_number(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_pr_payload("opened"))
    assert event.metadata["pr_number"] == 42


def test_transform_github_pr_returns_normalized_event(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_pr_payload("opened"))
    assert isinstance(event, NormalizedEvent)


# ---- GitHub Push ----

def make_push_payload() -> dict:
    return {
        "repository": {"full_name": "org/repo"},
        "ref": "refs/heads/main",
        "commits": [{"id": "abc"}, {"id": "def"}],
    }


def test_transform_github_push_event_type(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
    assert event.event_type == "push"


def test_transform_github_push_includes_commit_count(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
    assert event.metadata["commit_count"] == 2


def test_transform_github_push_includes_ref(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
    assert event.metadata["ref"] == "refs/heads/main"


def test_transform_github_push_severity_info(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
    assert event.severity == EventSeverity.INFO


# ---- GitHub Issues ----

def make_issue_payload(action: str = "opened") -> dict:
    return {
        "action": action,
        "repository": {"full_name": "org/repo"},
        "issue": {
            "number": 7,
            "title": "Bug in module",
        },
    }


def test_transform_github_issue_opened_severity_warning(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_issue_payload("opened"))
    assert event.severity == EventSeverity.WARNING


def test_transform_github_issue_closed_severity_info(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_issue_payload("closed"))
    assert event.severity == EventSeverity.INFO


def test_transform_github_issue_includes_issue_number(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_issue_payload("opened"))
    assert event.metadata["issue_number"] == 7


def test_transform_github_issue_event_type(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_issue_payload("opened"))
    assert event.event_type == "issues.opened"


# ---- GitHub Unknown fallback ----

def test_transform_github_unknown_event(transformer):
    payload = {"repository": {"full_name": "org/repo"}}
    event = transformer.transform(WebhookSource.GITHUB, payload)
    assert event.event_type == "unknown"
    assert event.severity == EventSeverity.INFO


# ---- PagerDuty ----

def make_pd_payload(urgency: str = "high") -> dict:
    return {
        "messages": [
            {
                "event": "incident.trigger",
                "incident": {
                    "id": "INC001",
                    "title": "Database down",
                    "summary": "DB is unreachable",
                    "urgency": urgency,
                    "service": {"summary": "payments-service"},
                },
            }
        ]
    }


def test_transform_pagerduty_high_urgency_critical(transformer):
    event = transformer.transform(WebhookSource.PAGERDUTY, make_pd_payload("high"))
    assert event.severity == EventSeverity.CRITICAL


def test_transform_pagerduty_low_urgency_warning(transformer):
    event = transformer.transform(WebhookSource.PAGERDUTY, make_pd_payload("low"))
    assert event.severity == EventSeverity.WARNING


def test_transform_pagerduty_includes_service_in_metadata(transformer):
    event = transformer.transform(WebhookSource.PAGERDUTY, make_pd_payload("high"))
    assert event.metadata["service"] == "payments-service"


def test_transform_pagerduty_includes_urgency_in_metadata(transformer):
    event = transformer.transform(WebhookSource.PAGERDUTY, make_pd_payload("high"))
    assert event.metadata["urgency"] == "high"


def test_transform_pagerduty_empty_messages_still_works(transformer):
    event = transformer.transform(WebhookSource.PAGERDUTY, {"messages": []})
    assert event.source == WebhookSource.PAGERDUTY
    assert event.event_type == "unknown"


def test_transform_pagerduty_returns_normalized_event(transformer):
    event = transformer.transform(WebhookSource.PAGERDUTY, make_pd_payload())
    assert isinstance(event, NormalizedEvent)


# ---- ServiceNow ----

def make_sn_payload(priority: int = 1) -> dict:
    return {
        "sys_id": "SYS123",
        "number": "INC0001234",
        "short_description": "Server is down",
        "description": "The primary DB server is unreachable.",
        "priority": priority,
        "state": "1",
        "event_type": "incident",
    }


def test_transform_servicenow_priority_1_critical(transformer):
    event = transformer.transform(WebhookSource.SERVICENOW, make_sn_payload(1))
    assert event.severity == EventSeverity.CRITICAL


def test_transform_servicenow_priority_2_critical(transformer):
    event = transformer.transform(WebhookSource.SERVICENOW, make_sn_payload(2))
    assert event.severity == EventSeverity.CRITICAL


def test_transform_servicenow_priority_3_warning(transformer):
    event = transformer.transform(WebhookSource.SERVICENOW, make_sn_payload(3))
    assert event.severity == EventSeverity.WARNING


def test_transform_servicenow_priority_4_info(transformer):
    event = transformer.transform(WebhookSource.SERVICENOW, make_sn_payload(4))
    assert event.severity == EventSeverity.INFO


def test_transform_servicenow_includes_sys_id(transformer):
    event = transformer.transform(WebhookSource.SERVICENOW, make_sn_payload(1))
    assert event.metadata["sys_id"] == "SYS123"


def test_transform_servicenow_returns_normalized_event(transformer):
    event = transformer.transform(WebhookSource.SERVICENOW, make_sn_payload(1))
    assert isinstance(event, NormalizedEvent)


# ---- Invalid source ----

def test_transform_invalid_source_raises(transformer):
    with pytest.raises(TransformError, match="No transformer for source"):
        transformer.transform("invalid_source", {})  # type: ignore[arg-type]


# ---- Unique event IDs ----

def test_each_transform_generates_unique_event_id(transformer):
    ids = set()
    for _ in range(10):
        event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
        ids.add(event.event_id)
    assert len(ids) == 10


def test_event_id_is_uuid_format(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
    assert UUID_RE.match(event.event_id), f"Not a UUID: {event.event_id}"


def test_transform_timestamp_is_datetime(transformer):
    event = transformer.transform(WebhookSource.GITHUB, make_push_payload())
    assert isinstance(event.timestamp, datetime)
