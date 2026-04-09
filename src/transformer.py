import uuid
from datetime import datetime, timezone
from typing import Any

from src.models import EventSeverity, NormalizedEvent, WebhookSource


class TransformError(Exception):
    pass


class WebhookTransformer:
    def transform(self, source: WebhookSource, payload: dict[str, Any]) -> NormalizedEvent:
        if source == WebhookSource.GITHUB:
            return self._transform_github(payload)
        elif source == WebhookSource.PAGERDUTY:
            return self._transform_pagerduty(payload)
        elif source == WebhookSource.SERVICENOW:
            return self._transform_servicenow(payload)
        raise TransformError(f"No transformer for source: {source}")

    def _transform_github(self, payload: dict) -> NormalizedEvent:
        action = payload.get("action", "")
        repo = payload.get("repository", {}).get("full_name", "unknown")
        now = datetime.now(timezone.utc)

        if "pull_request" in payload:
            pr = payload["pull_request"]
            return NormalizedEvent(
                event_id=str(uuid.uuid4()),
                source=WebhookSource.GITHUB,
                event_type=f"pull_request.{action}",
                severity=EventSeverity.INFO,
                title=f"PR {action}: {pr.get('title', 'Unknown')}",
                description=f"PR #{pr.get('number')} in {repo} was {action}",
                timestamp=now,
                raw_payload=payload,
                metadata={
                    "repo": repo,
                    "pr_number": pr.get("number"),
                    "author": pr.get("user", {}).get("login"),
                },
            )

        if "commits" in payload:
            commits = payload.get("commits", [])
            return NormalizedEvent(
                event_id=str(uuid.uuid4()),
                source=WebhookSource.GITHUB,
                event_type="push",
                severity=EventSeverity.INFO,
                title=f"Push to {repo}",
                description=f"{len(commits)} commit(s) pushed to {payload.get('ref', 'unknown')}",
                timestamp=now,
                raw_payload=payload,
                metadata={
                    "repo": repo,
                    "ref": payload.get("ref"),
                    "commit_count": len(commits),
                },
            )

        if "issue" in payload:
            issue = payload["issue"]
            severity = EventSeverity.WARNING if action == "opened" else EventSeverity.INFO
            return NormalizedEvent(
                event_id=str(uuid.uuid4()),
                source=WebhookSource.GITHUB,
                event_type=f"issues.{action}",
                severity=severity,
                title=f"Issue {action}: {issue.get('title', 'Unknown')}",
                description=f"Issue #{issue.get('number')} in {repo} was {action}",
                timestamp=now,
                raw_payload=payload,
                metadata={"repo": repo, "issue_number": issue.get("number")},
            )

        # Fallback for unknown GitHub event
        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=WebhookSource.GITHUB,
            event_type="unknown",
            severity=EventSeverity.INFO,
            title=f"GitHub event from {repo}",
            description="Unrecognized GitHub event type",
            timestamp=now,
            raw_payload=payload,
            metadata={"repo": repo},
        )

    def _transform_pagerduty(self, payload: dict) -> NormalizedEvent:
        messages = payload.get("messages", [])
        message = messages[0] if messages else {}
        incident = message.get("incident", {})
        event_type = message.get("event", "unknown")
        urgency = incident.get("urgency", "low")
        severity = EventSeverity.CRITICAL if urgency == "high" else EventSeverity.WARNING

        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=WebhookSource.PAGERDUTY,
            event_type=event_type,
            severity=severity,
            title=incident.get("title", "PagerDuty Incident"),
            description=incident.get("summary", "No description available"),
            timestamp=datetime.now(timezone.utc),
            raw_payload=payload,
            metadata={
                "incident_id": incident.get("id"),
                "service": incident.get("service", {}).get("summary", "unknown"),
                "urgency": urgency,
            },
        )

    def _transform_servicenow(self, payload: dict) -> NormalizedEvent:
        priority_severity = {
            "1": EventSeverity.CRITICAL,
            "2": EventSeverity.CRITICAL,
            "3": EventSeverity.WARNING,
        }
        priority = str(payload.get("priority", "4"))
        severity = priority_severity.get(priority, EventSeverity.INFO)

        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=WebhookSource.SERVICENOW,
            event_type=payload.get("event_type", "incident"),
            severity=severity,
            title=payload.get("short_description", "ServiceNow Incident"),
            description=payload.get("description", "No description available"),
            timestamp=datetime.now(timezone.utc),
            raw_payload=payload,
            metadata={
                "sys_id": payload.get("sys_id"),
                "number": payload.get("number"),
                "priority": priority,
                "state": payload.get("state"),
            },
        )
