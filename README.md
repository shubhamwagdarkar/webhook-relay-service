# webhook-relay-service

FastAPI service that receives webhooks from GitHub, PagerDuty, and ServiceNow, validates signatures, transforms payloads, and fans out to Slack, PostgreSQL, and RabbitMQ.

**Stack:** Python · FastAPI · pydantic v2 · httpx · aio-pika · psycopg2 · pytest-asyncio

---

## Architecture

```
                        ┌─────────────────────────────────┐
                        │       webhook-relay-service      │
                        │                                  │
  GitHub   ──────────►  │  POST /webhook/{source}          │
  PagerDuty ─────────►  │                                  │
  ServiceNow ────────►  │  1. Validate (HMAC / token)      │
                        │  2. Transform → NormalizedEvent  │──► Slack        (httpx)
                        │  3. Fan-out (asyncio.gather)     │──► PostgreSQL   (psycopg2)
                        │                                  │──► RabbitMQ     (aio-pika)
                        └─────────────────────────────────┘
```

---

## Supported Sources

| Source      | Auth Method               | Header                    |
|-------------|---------------------------|---------------------------|
| GitHub      | HMAC-SHA256               | `X-Hub-Signature-256`     |
| PagerDuty   | Bearer token              | `X-PagerDuty-Token`       |
| ServiceNow  | Bearer token              | `X-ServiceNow-Token`      |

---

## Setup

```bash
git clone https://github.com/your-username/webhook-relay-service.git
cd webhook-relay-service

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### Configure environment

```bash
cp .env.example .env
# Edit .env and fill in your secrets and connection strings
```

### Apply database schema

```bash
psql -U your_user -d your_database -f schema.sql
```

### Run the service

```bash
uvicorn main:app --reload
# Service available at http://localhost:8000
# Interactive docs at http://localhost:8000/docs
```

---

## Environment Variables

| Variable                  | Description                                      |
|---------------------------|--------------------------------------------------|
| `GITHUB_WEBHOOK_SECRET`   | Shared secret configured in GitHub webhook settings |
| `PAGERDUTY_WEBHOOK_TOKEN` | Token for authenticating PagerDuty webhooks      |
| `SERVICENOW_WEBHOOK_TOKEN`| Token for authenticating ServiceNow webhooks     |
| `SLACK_WEBHOOK_URL`       | Incoming webhook URL from Slack app              |
| `DATABASE_URL`            | PostgreSQL connection string                     |
| `RABBITMQ_URL`            | AMQP connection URL for RabbitMQ                 |

---

## API Endpoints

### `GET /health`

Returns service health status.

```json
{"status": "ok", "service": "webhook-relay-service"}
```

### `POST /webhook/{source}`

Accepts a webhook from `github`, `pagerduty`, or `servicenow`.

**Response:**

```json
{
  "event_id": "3f2504e0-4f89-11d3-9a0c-0305e82c3301",
  "source": "github",
  "fanout_results": [
    {"target": "slack", "success": true, "error": null},
    {"target": "postgres", "success": true, "error": null},
    {"target": "rabbitmq", "success": true, "error": null}
  ],
  "total_success": 3,
  "total_failure": 0
}
```

---

## Example Requests

### GitHub push

```bash
BODY='{"commits": [{"id": "abc"}], "ref": "refs/heads/main", "repository": {"full_name": "org/repo"}}'
SIG=$(echo -n "$BODY" | openssl dgst -sha256 -hmac "$GITHUB_WEBHOOK_SECRET" | sed 's/.* /sha256=/')

curl -X POST http://localhost:8000/webhook/github \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: $SIG" \
  -d "$BODY"
```

### PagerDuty incident

```bash
curl -X POST http://localhost:8000/webhook/pagerduty \
  -H "Content-Type: application/json" \
  -H "X-PagerDuty-Token: $PAGERDUTY_WEBHOOK_TOKEN" \
  -d '{"messages": [{"event": "incident.trigger", "incident": {"id": "INC001", "title": "DB Down", "urgency": "high", "service": {"summary": "payments"}}}]}'
```

### ServiceNow incident

```bash
curl -X POST http://localhost:8000/webhook/servicenow \
  -H "Content-Type: application/json" \
  -H "X-ServiceNow-Token: $SERVICENOW_WEBHOOK_TOKEN" \
  -d '{"sys_id": "abc123", "number": "INC0001234", "short_description": "Server unreachable", "priority": 1}'
```

---

## Running Tests

```bash
pytest
```

All tests run without any live connections. The fanout layer (Slack, PostgreSQL, RabbitMQ) is fully mocked, and FastAPI dependencies are overridden via `app.dependency_overrides`.

---

## What I Learned

- `hmac.compare_digest()` is essential for signature validation -- a naive string equality check leaks timing information that can be exploited to forge signatures
- `asyncio.gather(return_exceptions=True)` is the correct pattern for parallel fan-out: each target fails independently without blocking the others
- FastAPI's dependency injection system makes testing async routes straightforward -- swap out real clients for mocks with zero production code changes
- psycopg2 is synchronous and must be run in a thread pool executor to avoid blocking the async event loop
