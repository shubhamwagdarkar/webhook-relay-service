import asyncio
import json
import logging

import aio_pika
import httpx
import psycopg2

from src.models import EventSeverity, FanoutResult, FanoutTarget, NormalizedEvent

logger = logging.getLogger(__name__)

_COLOR_MAP = {
    EventSeverity.INFO: "good",
    EventSeverity.WARNING: "warning",
    EventSeverity.CRITICAL: "danger",
}
_EMOJI_MAP = {
    EventSeverity.INFO: ":information_source:",
    EventSeverity.WARNING: ":warning:",
    EventSeverity.CRITICAL: ":rotating_light:",
}


class FanoutService:
    def __init__(
        self,
        slack_url: str = "",
        db_dsn: str = "",
        rabbitmq_url: str = "",
        exchange_name: str = "webhook.events",
    ):
        self.slack_url = slack_url
        self.db_dsn = db_dsn
        self.rabbitmq_url = rabbitmq_url
        self.exchange_name = exchange_name

    async def fanout(self, event: NormalizedEvent) -> list[FanoutResult]:
        results = await asyncio.gather(
            self._send_slack(event),
            self._save_postgres(event),
            self._publish_rabbitmq(event),
            return_exceptions=True,
        )
        fanout_results = []
        targets = [FanoutTarget.SLACK, FanoutTarget.POSTGRES, FanoutTarget.RABBITMQ]
        for target, result in zip(targets, results):
            if isinstance(result, FanoutResult):
                fanout_results.append(result)
            else:
                fanout_results.append(
                    FanoutResult(target=target, success=False, error=str(result))
                )
        return fanout_results

    async def _send_slack(self, event: NormalizedEvent) -> FanoutResult:
        if not self.slack_url:
            return FanoutResult(
                target=FanoutTarget.SLACK, success=False, error="Slack not configured"
            )
        payload = {
            "text": f"{_EMOJI_MAP[event.severity]} *{event.title}*",
            "attachments": [
                {
                    "color": _COLOR_MAP[event.severity],
                    "fields": [
                        {"title": "Source", "value": event.source.value, "short": True},
                        {"title": "Type", "value": event.event_type, "short": True},
                        {"title": "Description", "value": event.description, "short": False},
                    ],
                    "footer": f"event_id: {event.event_id}",
                    "ts": int(event.timestamp.timestamp()),
                }
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self.slack_url, json=payload)
                if resp.status_code != 200:
                    return FanoutResult(
                        target=FanoutTarget.SLACK,
                        success=False,
                        error=f"Slack returned HTTP {resp.status_code}",
                    )
            return FanoutResult(target=FanoutTarget.SLACK, success=True)
        except Exception as exc:
            logger.exception("Slack fanout failed")
            return FanoutResult(target=FanoutTarget.SLACK, success=False, error=str(exc))

    async def _save_postgres(self, event: NormalizedEvent) -> FanoutResult:
        if not self.db_dsn:
            return FanoutResult(
                target=FanoutTarget.POSTGRES, success=False, error="PostgreSQL not configured"
            )
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._sync_save_postgres, event)
            return FanoutResult(target=FanoutTarget.POSTGRES, success=True)
        except Exception as exc:
            logger.exception("PostgreSQL fanout failed")
            return FanoutResult(target=FanoutTarget.POSTGRES, success=False, error=str(exc))

    def _sync_save_postgres(self, event: NormalizedEvent) -> None:
        conn = psycopg2.connect(self.db_dsn)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO webhook_events
                        (event_id, source, event_type, severity, title, description, payload, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (event_id) DO NOTHING
                    """,
                    (
                        event.event_id,
                        event.source.value,
                        event.event_type,
                        event.severity.value,
                        event.title,
                        event.description,
                        json.dumps(event.raw_payload),
                        json.dumps(event.metadata),
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    async def _publish_rabbitmq(self, event: NormalizedEvent) -> FanoutResult:
        if not self.rabbitmq_url:
            return FanoutResult(
                target=FanoutTarget.RABBITMQ, success=False, error="RabbitMQ not configured"
            )
        try:
            connection = await aio_pika.connect_robust(self.rabbitmq_url)
            async with connection:
                channel = await connection.channel()
                exchange = await channel.declare_exchange(
                    self.exchange_name, aio_pika.ExchangeType.TOPIC, durable=True
                )
                routing_key = f"webhook.{event.source.value}"
                message = aio_pika.Message(
                    body=event.model_dump_json().encode(),
                    content_type="application/json",
                )
                await exchange.publish(message, routing_key=routing_key)
            return FanoutResult(target=FanoutTarget.RABBITMQ, success=True)
        except Exception as exc:
            logger.exception("RabbitMQ fanout failed")
            return FanoutResult(target=FanoutTarget.RABBITMQ, success=False, error=str(exc))
