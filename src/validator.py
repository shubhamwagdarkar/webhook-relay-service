import hashlib
import hmac
from src.models import WebhookSource


class SignatureValidationError(Exception):
    pass


class WebhookValidator:
    def __init__(
        self,
        github_secret: str = "",
        pagerduty_token: str = "",
        servicenow_token: str = "",
    ):
        self.github_secret = github_secret
        self.pagerduty_token = pagerduty_token
        self.servicenow_token = servicenow_token

    def validate(self, source: WebhookSource, headers: dict, body: bytes) -> bool:
        if source == WebhookSource.GITHUB:
            return self._validate_github(headers, body)
        elif source == WebhookSource.PAGERDUTY:
            return self._validate_pagerduty(headers)
        elif source == WebhookSource.SERVICENOW:
            return self._validate_servicenow(headers)
        raise SignatureValidationError(f"Unknown source: {source}")

    def _validate_github(self, headers: dict, body: bytes) -> bool:
        signature = headers.get("x-hub-signature-256", "")
        if not signature:
            raise SignatureValidationError("Missing X-Hub-Signature-256 header")
        if not signature.startswith("sha256="):
            raise SignatureValidationError("Invalid signature format -- expected sha256= prefix")
        expected = "sha256=" + hmac.new(
            self.github_secret.encode(), body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise SignatureValidationError("GitHub HMAC signature mismatch")
        return True

    def _validate_pagerduty(self, headers: dict) -> bool:
        token = headers.get("x-pagerduty-token", "")
        if not token:
            raise SignatureValidationError("Missing X-PagerDuty-Token header")
        if not hmac.compare_digest(token, self.pagerduty_token):
            raise SignatureValidationError("Invalid PagerDuty token")
        return True

    def _validate_servicenow(self, headers: dict) -> bool:
        token = headers.get("x-servicenow-token", "")
        if not token:
            raise SignatureValidationError("Missing X-ServiceNow-Token header")
        if not hmac.compare_digest(token, self.servicenow_token):
            raise SignatureValidationError("Invalid ServiceNow token")
        return True
