import hashlib
import hmac as hmac_lib
import pytest

from src.models import WebhookSource
from src.validator import SignatureValidationError, WebhookValidator


def make_github_sig(secret: str, body: bytes) -> str:
    return "sha256=" + hmac_lib.new(secret.encode(), body, hashlib.sha256).hexdigest()


SECRET = "my-github-secret"
PD_TOKEN = "pd-token-abc"
SN_TOKEN = "sn-token-xyz"


@pytest.fixture
def validator():
    return WebhookValidator(
        github_secret=SECRET,
        pagerduty_token=PD_TOKEN,
        servicenow_token=SN_TOKEN,
    )


# --- GitHub ---

def test_github_valid_signature_passes(validator):
    body = b'{"action": "opened"}'
    sig = make_github_sig(SECRET, body)
    result = validator.validate(WebhookSource.GITHUB, {"x-hub-signature-256": sig}, body)
    assert result is True


def test_github_invalid_signature_raises(validator):
    body = b'{"action": "opened"}'
    with pytest.raises(SignatureValidationError, match="mismatch"):
        validator.validate(
            WebhookSource.GITHUB,
            {"x-hub-signature-256": "sha256=badhash"},
            body,
        )


def test_github_missing_signature_header_raises(validator):
    body = b'{"action": "opened"}'
    with pytest.raises(SignatureValidationError, match="Missing X-Hub-Signature-256"):
        validator.validate(WebhookSource.GITHUB, {}, body)


def test_github_sig_without_sha256_prefix_raises(validator):
    body = b'{"action": "opened"}'
    with pytest.raises(SignatureValidationError, match="Invalid signature format"):
        validator.validate(
            WebhookSource.GITHUB,
            {"x-hub-signature-256": "md5=somehash"},
            body,
        )


def test_github_empty_body_validates(validator):
    body = b""
    sig = make_github_sig(SECRET, body)
    result = validator.validate(WebhookSource.GITHUB, {"x-hub-signature-256": sig}, body)
    assert result is True


def test_github_body_mismatch_fails(validator):
    body = b'{"action": "opened"}'
    sig = make_github_sig(SECRET, b'{"action": "closed"}')
    with pytest.raises(SignatureValidationError, match="mismatch"):
        validator.validate(WebhookSource.GITHUB, {"x-hub-signature-256": sig}, body)


# --- PagerDuty ---

def test_pagerduty_valid_token_passes(validator):
    result = validator.validate(
        WebhookSource.PAGERDUTY,
        {"x-pagerduty-token": PD_TOKEN},
        b"",
    )
    assert result is True


def test_pagerduty_invalid_token_raises(validator):
    with pytest.raises(SignatureValidationError, match="Invalid PagerDuty token"):
        validator.validate(
            WebhookSource.PAGERDUTY,
            {"x-pagerduty-token": "wrong-token"},
            b"",
        )


def test_pagerduty_missing_header_raises(validator):
    with pytest.raises(SignatureValidationError, match="Missing X-PagerDuty-Token"):
        validator.validate(WebhookSource.PAGERDUTY, {}, b"")


# --- ServiceNow ---

def test_servicenow_valid_token_passes(validator):
    result = validator.validate(
        WebhookSource.SERVICENOW,
        {"x-servicenow-token": SN_TOKEN},
        b"",
    )
    assert result is True


def test_servicenow_invalid_token_raises(validator):
    with pytest.raises(SignatureValidationError, match="Invalid ServiceNow token"):
        validator.validate(
            WebhookSource.SERVICENOW,
            {"x-servicenow-token": "bad-token"},
            b"",
        )


def test_servicenow_missing_token_header_raises(validator):
    with pytest.raises(SignatureValidationError, match="Missing X-ServiceNow-Token"):
        validator.validate(WebhookSource.SERVICENOW, {}, b"")


# --- General dispatch ---

def test_validate_dispatches_github(validator):
    body = b'{"test": 1}'
    sig = make_github_sig(SECRET, body)
    assert validator.validate(WebhookSource.GITHUB, {"x-hub-signature-256": sig}, body) is True


def test_validate_dispatches_pagerduty(validator):
    assert validator.validate(
        WebhookSource.PAGERDUTY, {"x-pagerduty-token": PD_TOKEN}, b""
    ) is True


def test_validate_dispatches_servicenow(validator):
    assert validator.validate(
        WebhookSource.SERVICENOW, {"x-servicenow-token": SN_TOKEN}, b""
    ) is True


# --- Constructor defaults ---

def test_constructor_accepts_empty_defaults():
    v = WebhookValidator()
    assert v.github_secret == ""
    assert v.pagerduty_token == ""
    assert v.servicenow_token == ""


# --- Header keys are lowercase ---

def test_headers_are_lowercase(validator):
    body = b"hello"
    sig = make_github_sig(SECRET, body)
    # FastAPI lowercases headers; we pass lowercase keys directly
    result = validator.validate(WebhookSource.GITHUB, {"x-hub-signature-256": sig}, body)
    assert result is True


# --- SignatureValidationError is an Exception subclass ---

def test_signature_validation_error_is_exception():
    err = SignatureValidationError("test error")
    assert isinstance(err, Exception)


# --- validate() returns True on success ---

def test_validate_returns_true_on_github_success(validator):
    body = b'{"x": 1}'
    sig = make_github_sig(SECRET, body)
    assert validator.validate(WebhookSource.GITHUB, {"x-hub-signature-256": sig}, body) is True


def test_validate_returns_true_on_pagerduty_success(validator):
    assert validator.validate(
        WebhookSource.PAGERDUTY, {"x-pagerduty-token": PD_TOKEN}, b""
    ) is True


def test_validate_returns_true_on_servicenow_success(validator):
    assert validator.validate(
        WebhookSource.SERVICENOW, {"x-servicenow-token": SN_TOKEN}, b""
    ) is True
