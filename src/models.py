from enum import Enum
from typing import Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field


class WebhookSource(str, Enum):
    GITHUB = "github"
    PAGERDUTY = "pagerduty"
    SERVICENOW = "servicenow"


class FanoutTarget(str, Enum):
    SLACK = "slack"
    POSTGRES = "postgres"
    RABBITMQ = "rabbitmq"


class EventSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class NormalizedEvent(BaseModel):
    event_id: str
    source: WebhookSource
    event_type: str
    severity: EventSeverity
    title: str
    description: str
    timestamp: datetime
    raw_payload: dict[str, Any]
    metadata: dict[str, Any] = Field(default_factory=dict)


class FanoutResult(BaseModel):
    target: FanoutTarget
    success: bool
    error: Optional[str] = None


class RelayResponse(BaseModel):
    event_id: str
    source: WebhookSource
    fanout_results: list[FanoutResult]
    total_success: int
    total_failure: int
