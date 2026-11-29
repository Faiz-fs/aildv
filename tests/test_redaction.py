"""Regression tests for redaction at AILDV's output boundaries."""

from aildv.redaction import redact, redact_data


def test_bearer_and_basic_authorization():
    value = "Authorization: Bearer short-lived.token-value\nAuthorization: Basic dXNlcjpwYXNz"
    result = redact(value)
    assert "short-lived.token-value" not in result
    assert "dXNlcjpwYXNz" not in result
    assert result.count("[REDACTED]") == 2


def test_cloud_access_keys_and_session_tokens():
    value = (
        "AWS_ACCESS_KEY_ID=AKIA1234567890123456\n"
        "AWS_SECRET_ACCESS_KEY='example-secret-value'\n"
        "AWS_SESSION_TOKEN: example-session-token\n"
    )
    result = redact(value)
    for secret in ("AKIA1234567890123456", "example-secret-value", "example-session-token"):
        assert secret not in result
    assert "AWS_ACCESS_KEY_ID" in result


def test_json_and_url_query_credentials():
    value = (
        '{"access_token":"abc.def.ghi", "refresh_token": "secret2", '
        '"client_secret":"secret3"}\n'
        "http://127.0.0.1/status?token=secret4&limit=10"
    )
    result = redact(value)
    for secret in ("abc.def.ghi", "secret2", "secret3", "secret4"):
        assert secret not in result
    assert "limit=10" in result


def test_nested_structures_and_sensitive_fields():
    payload = {
        "authorization": "Bearer abc",
        "headers": {"X-Api-Key": "key123", "Accept": "application/json"},
        "argv": ["curl", "-H", "Authorization: Bearer private456"],
        "output": "AWS_SECRET_ACCESS_KEY=top-secret",
        "status": "passed",
    }
    sanitized = redact_data(payload)
    assert sanitized["authorization"] == "[REDACTED]"
    assert sanitized["headers"]["X-Api-Key"] == "[REDACTED]"
    assert sanitized["headers"]["Accept"] == "application/json"
    assert "private456" not in str(sanitized)
    assert "top-secret" not in str(sanitized)
    assert sanitized["status"] == "passed"
    assert payload["authorization"] == "Bearer abc"  # Never mutate the input.


def test_normal_local_development_configuration_is_unchanged():
    value = "AWS_PROFILE=development\nAWS_REGION=us-east-1\nMODEL_URI=s3://my-bucket/model.pkl"
    assert redact(value) == value


def test_redaction_is_idempotent():
    value = "Authorization: Bearer abc123\nAWS_SECRET_ACCESS_KEY=def456"
    assert redact(redact(value)) == redact(value)


def test_sensitive_cli_flag_values():
    value = "curl --token secret12 --api-key=secret34 -H 'Authorization: Bearer xyz'"
    result = redact(value)
    for secret in ("secret12", "secret34", "xyz"):
        assert secret not in result


def test_split_cli_argument_credentials_are_hidden():
    args = ["curl", "--token", "token-from-user", "--api-key", "api-key-value", "--fail"]
    assert redact_data(args) == [
        "curl", "--token", "[REDACTED]", "--api-key", "[REDACTED]", "--fail",
    ]
