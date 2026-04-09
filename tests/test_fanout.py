import pytest
from unittest.mock import AsyncMock, MagicMock, patch, call
from datetime import datetime, timezone

from src.fanout import FanoutService
from src.models import EventSeverity, FanoutTarget, NormalizedEvent, WebhookSource


@pytest.fixture
def sample_event():
    return NormalizedEvent(
        event_id="test-id-123",
        source=WebhookSource.GITHUB,
        event_type="push",
        severity=EventSeverity.INFO,
        title="Push to repo",
        description="2 commits pushed",
        timestamp=datetime.now(timezone.utc),
        raw_payload={"ref": "refs/heads/main"},
        metadata={"repo": "org/repo"},
    )


@pytest.fixture
def critical_event():
    return NormalizedEvent(
        event_id="crit-id-456",
        source=WebhookSource.PAGERDUTY,
        event_type="incident.trigger",
        severity=EventSeverity.CRITICAL,
        title="DB down",
        description="Database unreachable",
        timestamp=datetime.now(timezone.utc),
        raw_payload={},
        metadata={},
    )


@pytest.fixture
def warning_event():
    return NormalizedEvent(
        event_id="warn-id-789",
        source=WebhookSource.SERVICENOW,
        event_type="incident",
        severity=EventSeverity.WARNING,
        title="High CPU",
        description="CPU above threshold",
        timestamp=datetime.now(timezone.utc),
        raw_payload={},
        metadata={},
    )


# ---- fanout() aggregate behaviour ----

@patch("src.fanout.aio_pika.connect_robust")
@patch("src.fanout.psycopg2.connect")
@patch("src.fanout.httpx.AsyncClient")
async def test_fanout_returns_exactly_three_results(mock_client_cls, mock_pg, mock_amqp, sample_event):
    _setup_httpx_mock(mock_client_cls, 200)
    _setup_psycopg2_mock(mock_pg)
    _setup_aiopika_mock(mock_amqp)

    svc = FanoutService(slack_url="http://slack", db_dsn="pg://x", rabbitmq_url="amqp://x")
    results = await svc.fanout(sample_event)
    assert len(results) == 3


@patch("src.fanout.aio_pika.connect_robust")
@patch("src.fanout.psycopg2.connect")
@patch("src.fanout.httpx.AsyncClient")
async def test_fanout_results_have_correct_targets(mock_client_cls, mock_pg, mock_amqp, sample_event):
    _setup_httpx_mock(mock_client_cls, 200)
    _setup_psycopg2_mock(mock_pg)
    _setup_aiopika_mock(mock_amqp)

    svc = FanoutService(slack_url="http://slack", db_dsn="pg://x", rabbitmq_url="amqp://x")
    results = await svc.fanout(sample_event)
    targets = {r.target for r in results}
    assert FanoutTarget.SLACK in targets
    assert FanoutTarget.POSTGRES in targets
    assert FanoutTarget.RABBITMQ in targets


# ---- Slack ----

@patch("src.fanout.httpx.AsyncClient")
async def test_send_slack_success(mock_client_cls, sample_event):
    _setup_httpx_mock(mock_client_cls, 200)
    svc = FanoutService(slack_url="http://hooks.slack.com/test")
    result = await svc._send_slack(sample_event)
    assert result.success is True
    assert result.target == FanoutTarget.SLACK


@patch("src.fanout.httpx.AsyncClient")
async def test_send_slack_failure_on_non_200(mock_client_cls, sample_event):
    _setup_httpx_mock(mock_client_cls, 500)
    svc = FanoutService(slack_url="http://hooks.slack.com/test")
    result = await svc._send_slack(sample_event)
    assert result.success is False
    assert "500" in result.error


@patch("src.fanout.httpx.AsyncClient")
async def test_send_slack_exception_returns_failure(mock_client_cls, sample_event):
    mock_client = AsyncMock()
    mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(side_effect=Exception("Network error"))

    svc = FanoutService(slack_url="http://hooks.slack.com/test")
    result = await svc._send_slack(sample_event)
    assert result.success is False
    assert "Network error" in result.error


async def test_send_slack_not_configured_returns_failure(sample_event):
    svc = FanoutService(slack_url="")
    result = await svc._send_slack(sample_event)
    assert result.success is False
    assert "Slack not configured" in result.error


@patch("src.fanout.httpx.AsyncClient")
async def test_critical_event_uses_danger_color(mock_client_cls, critical_event):
    captured = {}

    async def capture_post(url, json=None, **kwargs):
        captured["payload"] = json
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        return mock_resp

    mock_client = AsyncMock()
    mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = capture_post

    svc = FanoutService(slack_url="http://hooks.slack.com/test")
    await svc._send_slack(critical_event)
    assert captured["payload"]["attachments"][0]["color"] == "danger"


@patch("src.fanout.httpx.AsyncClient")
async def test_warning_event_uses_warning_color(mock_client_cls, warning_event):
    captured = {}

    async def capture_post(url, json=None, **kwargs):
        captured["payload"] = json
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        return mock_resp

    mock_client = AsyncMock()
    mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = capture_post

    svc = FanoutService(slack_url="http://hooks.slack.com/test")
    await svc._send_slack(warning_event)
    assert captured["payload"]["attachments"][0]["color"] == "warning"


@patch("src.fanout.httpx.AsyncClient")
async def test_info_event_uses_good_color(mock_client_cls, sample_event):
    captured = {}

    async def capture_post(url, json=None, **kwargs):
        captured["payload"] = json
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        return mock_resp

    mock_client = AsyncMock()
    mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = capture_post

    svc = FanoutService(slack_url="http://hooks.slack.com/test")
    await svc._send_slack(sample_event)
    assert captured["payload"]["attachments"][0]["color"] == "good"


# ---- PostgreSQL ----

@patch("src.fanout.psycopg2.connect")
async def test_save_postgres_success(mock_connect, sample_event):
    _setup_psycopg2_mock(mock_connect)
    svc = FanoutService(db_dsn="postgresql://localhost/test")
    result = await svc._save_postgres(sample_event)
    assert result.success is True
    assert result.target == FanoutTarget.POSTGRES


@patch("src.fanout.psycopg2.connect")
async def test_save_postgres_operational_error(mock_connect, sample_event):
    import psycopg2
    mock_connect.side_effect = psycopg2.OperationalError("Connection refused")
    svc = FanoutService(db_dsn="postgresql://localhost/test")
    result = await svc._save_postgres(sample_event)
    assert result.success is False
    assert result.error is not None


async def test_save_postgres_not_configured_returns_failure(sample_event):
    svc = FanoutService(db_dsn="")
    result = await svc._save_postgres(sample_event)
    assert result.success is False
    assert "PostgreSQL not configured" in result.error


@patch("src.fanout.psycopg2.connect")
def test_sync_save_postgres_executes_insert(mock_connect, sample_event):
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
    mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
    mock_connect.return_value = mock_conn

    svc = FanoutService(db_dsn="postgresql://localhost/test")
    svc._sync_save_postgres(sample_event)

    mock_cursor.execute.assert_called_once()
    sql = mock_cursor.execute.call_args[0][0]
    assert "INSERT INTO webhook_events" in sql


# ---- RabbitMQ ----

@patch("src.fanout.aio_pika.connect_robust")
async def test_publish_rabbitmq_success(mock_connect, sample_event):
    _setup_aiopika_mock(mock_connect)
    svc = FanoutService(rabbitmq_url="amqp://guest:guest@localhost/")
    result = await svc._publish_rabbitmq(sample_event)
    assert result.success is True
    assert result.target == FanoutTarget.RABBITMQ


@patch("src.fanout.aio_pika.connect_robust")
async def test_publish_rabbitmq_exception_returns_failure(mock_connect, sample_event):
    mock_connect.side_effect = Exception("AMQP connection refused")
    svc = FanoutService(rabbitmq_url="amqp://guest:guest@localhost/")
    result = await svc._publish_rabbitmq(sample_event)
    assert result.success is False
    assert "AMQP connection refused" in result.error


async def test_publish_rabbitmq_not_configured_returns_failure(sample_event):
    svc = FanoutService(rabbitmq_url="")
    result = await svc._publish_rabbitmq(sample_event)
    assert result.success is False
    assert "RabbitMQ not configured" in result.error


# ---- FanoutResult targets ----

async def test_fanout_result_slack_target(sample_event):
    svc = FanoutService(slack_url="")
    result = await svc._send_slack(sample_event)
    assert result.target == FanoutTarget.SLACK


# ---- Independent failure handling ----

async def test_fanout_catches_exceptions_independently(sample_event):
    svc = FanoutService(slack_url="", db_dsn="", rabbitmq_url="")
    results = await svc.fanout(sample_event)
    # All three should report failure but no exception should propagate
    assert len(results) == 3
    for r in results:
        assert r.success is False


# ---- Helpers ----

def _setup_httpx_mock(mock_client_cls, status_code: int):
    mock_client = AsyncMock()
    mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_client.post = AsyncMock(return_value=mock_resp)


def _setup_psycopg2_mock(mock_connect):
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
    mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
    mock_connect.return_value = mock_conn


def _setup_aiopika_mock(mock_connect):
    mock_connection = AsyncMock()
    mock_connection.__aenter__ = AsyncMock(return_value=mock_connection)
    mock_connection.__aexit__ = AsyncMock(return_value=False)
    mock_channel = AsyncMock()
    mock_exchange = AsyncMock()
    mock_connection.channel = AsyncMock(return_value=mock_channel)
    mock_channel.declare_exchange = AsyncMock(return_value=mock_exchange)
    mock_exchange.publish = AsyncMock()
    mock_connect.return_value = mock_connection
