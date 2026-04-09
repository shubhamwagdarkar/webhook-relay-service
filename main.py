import json
import logging
import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request

from src.fanout import FanoutService
from src.models import RelayResponse, WebhookSource
from src.transformer import WebhookTransformer
from src.validator import SignatureValidationError, WebhookValidator

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Webhook Relay Service",
    description=(
        "Receives webhooks from GitHub, PagerDuty, and ServiceNow -- "
        "validates, transforms, and fans out to Slack, PostgreSQL, and RabbitMQ."
    ),
    version="1.0.0",
)


def get_validator() -> WebhookValidator:
    return WebhookValidator(
        github_secret=os.getenv("GITHUB_WEBHOOK_SECRET", ""),
        pagerduty_token=os.getenv("PAGERDUTY_WEBHOOK_TOKEN", ""),
        servicenow_token=os.getenv("SERVICENOW_WEBHOOK_TOKEN", ""),
    )


def get_transformer() -> WebhookTransformer:
    return WebhookTransformer()


def get_fanout() -> FanoutService:
    return FanoutService(
        slack_url=os.getenv("SLACK_WEBHOOK_URL", ""),
        db_dsn=os.getenv("DATABASE_URL", ""),
        rabbitmq_url=os.getenv("RABBITMQ_URL", ""),
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "webhook-relay-service"}


@app.post("/webhook/{source}", response_model=RelayResponse)
async def receive_webhook(
    source: WebhookSource,
    request: Request,
    validator: WebhookValidator = Depends(get_validator),
    transformer: WebhookTransformer = Depends(get_transformer),
    fanout_service: FanoutService = Depends(get_fanout),
):
    body = await request.body()
    headers = dict(request.headers)

    try:
        validator.validate(source, headers, body)
    except SignatureValidationError as exc:
        logger.warning("Signature validation failed for %s: %s", source, exc)
        raise HTTPException(status_code=401, detail=str(exc))

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Request body must be valid JSON")

    event = transformer.transform(source, payload)
    logger.info("Relaying event %s from %s (type=%s)", event.event_id, source, event.event_type)

    results = await fanout_service.fanout(event)

    return RelayResponse(
        event_id=event.event_id,
        source=source,
        fanout_results=results,
        total_success=sum(1 for r in results if r.success),
        total_failure=sum(1 for r in results if not r.success),
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
