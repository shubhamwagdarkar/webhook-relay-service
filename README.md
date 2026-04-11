# webhook-relay-service

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-336791?logo=postgresql&logoColor=white)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3.12-FF6600?logo=rabbitmq&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

> **Enterprise async webhook relay** — receives events from GitHub, PagerDuty, and ServiceNow, validates HMAC signatures, normalizes payloads, and fans out in parallel to Slack, PostgreSQL, and RabbitMQ.

---

## Why This Project

Enterprise platforms generate webhook events across dozens of tools — GitHub pushes, PagerDuty alerts, ServiceNow incidents. This service provides a **single, secure ingestion layer** that:

- Validates authenticity before processing (no spoofed webhooks)
- Normalizes diverse payload shapes into a consistent `NormalizedEvent` schema
- Fans out to all downstream systems **concurrently** via `asyncio.gather`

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

## Key Highlights

| Feature | Detail |
|---------|--------|
| **Multi-source ingestion** | GitHub (HMAC-SHA256), PagerDuty (bearer token), ServiceNow (bearer token) |
| **Async fan-out** | All 3 downstream targets hit in parallel — no sequential bottleneck |
| **Payload normalization** | Pydantic v2 `NormalizedEvent` schema — consistent shape regardless of source |
| **Security-first** | Signature/token validation before any processing; rejects unauthenticated requests |
| **Tested** | pytest-asyncio test suite with mocked downstream targets |

---

## Demo

```bash
# Send a test GitHub webhook
curl -X POST http://localhost:8000/webhook/github \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=<computed_sig>" \
  -d '{"action": "opened", "repository": {"full_name": "org/repo"}, "sender": {"login": "user"}}'

# Response
{
  "status": "ok",
  "source": "github",
  "event_id": "evt_3a7f1b2c",
  "fanout": {
    "slack": "delivered",
    "postgres": "inserted",
    "rabbitmq": "published"
  }
}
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
git clone https://github.com/shubhamwagdarkar/webhook-relay-service.git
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

## Stack

`Python 3.11` · `FastAPI` · `Pydantic v2` · `httpx` · `aio-pika` · `psycopg2` · `pytest-asyncio`
