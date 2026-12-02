"""AC2 — session_key and openid appear in neither the response body nor the logs."""
import json

from tests.helpers import SUCCESS_PAYLOAD, mock_success


def _walk(node, harvested: list) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            harvested.append(("key", str(key)))
            _walk(value, harvested)
    elif isinstance(node, list):
        for item in node:
            _walk(item, harvested)
    else:
        harvested.append(("value", str(node)))


def test_no_secret_in_response_body_or_logs(client, wechat_mock, capsys, settings):
    import jwt as pyjwt

    from app.logging_setup import configure_logging

    configure_logging("INFO")  # bind to the current (captured) stdout
    mock_success(wechat_mock)
    resp = client.post("/api/mini/auth/login", json={"code": "good-code-1"})
    assert resp.status_code == 200

    # 1) recursive scan of the response body: keys and values
    harvested: list = []
    _walk(resp.json(), harvested)
    # also decode the JWT and scan its claims the same way — a secret hidden
    # inside the token would otherwise evade the plain string comparison
    claims = pyjwt.decode(resp.json()["token"], settings.jwt_secret, algorithms=["HS256"])
    _walk(claims, harvested)
    for kind, text in harvested:
        if kind == "key":
            assert text.lower() not in {"session_key", "openid", "unionid"}, f"leaked key: {text}"
        else:
            assert text != SUCCESS_PAYLOAD["session_key"], "session_key value leaked"
            assert text != SUCCESS_PAYLOAD["openid"], "openid value leaked"

    # 2) captured stdout log stream (structlog JSON lines)
    out = capsys.readouterr().out
    assert SUCCESS_PAYLOAD["session_key"] not in out, "session_key value in logs"
    assert SUCCESS_PAYLOAD["openid"] not in out, "openid value in logs"
    for line in out.splitlines():
        if not line.startswith("{"):
            continue
        record = json.loads(line)
        for key, value in record.items():
            if key.lower() in {"session_key", "openid", "unionid"}:
                assert value == "[REDACTED]", f"unredacted secret key in log: {key}"


def test_redaction_processor_rewrites_even_if_logged():
    """Defense-in-depth: an accidental log call still cannot leak the value."""
    from app.logging_setup import redact_secrets

    event = redact_secrets(None, "info", {"event": "debug dump", "session_key": "abc", "openid": "oX"})
    assert event["session_key"] == "[REDACTED]"
    assert event["openid"] == "[REDACTED]"
