"""AC1 — four login scenarios via respx (no real WeChat access)."""
import jwt as pyjwt

from tests.helpers import mock_success, mock_errcode


def test_login_success_returns_token_and_claims(client, wechat_mock, settings):
    mock_success(wechat_mock)
    resp = client.post("/api/mini/auth/login", json={"code": "good-code-1"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == {"token", "expires_in", "auth_status", "enterprise_role"}
    assert body["expires_in"] == 7200
    claims = pyjwt.decode(body["token"], settings.jwt_secret, algorithms=["HS256"])
    assert claims["typ"] == "mini"
    assert claims["auth_status"] == "active"
    assert claims["org_id"] == settings.default_org_id
    assert claims["site_id"] == settings.default_site_id
    assert claims["exp"] - claims["iat"] == 7200
    import uuid as uuid_lib
    assert str(uuid_lib.UUID(claims["sub"])) == claims["sub"]  # sub is the mini_user_id (UUID)


def test_invalid_code_returns_400_wx_code_invalid(client, wechat_mock):
    mock_errcode(wechat_mock, 40029)
    resp = client.post("/api/mini/auth/login", json={"code": "bad-code"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "WX_CODE_INVALID"


def test_wechat_rate_limit_returns_429(client, wechat_mock):
    mock_errcode(wechat_mock, 45011)
    resp = client.post("/api/mini/auth/login", json={"code": "any-code"})
    assert resp.status_code == 429
    assert resp.json()["code"] == "WX_RATE_LIMITED"


def test_wechat_timeout_returns_502_no_retry(client, wechat_mock):
    import httpx

    wechat_mock.side_effect = httpx.TimeoutException("upstream did not answer within 3s")
    resp = client.post("/api/mini/auth/login", json={"code": "any-code"})
    assert resp.status_code == 502
    assert resp.json()["code"] == "WX_UPSTREAM_ERROR"
    # single-shot policy: exactly one upstream call, no retry
    assert wechat_mock.call_count == 1


def test_wechat_5xx_returns_502_no_retry(client, wechat_mock):
    wechat_mock.respond(status_code=500)
    resp = client.post("/api/mini/auth/login", json={"code": "any-code"})
    assert resp.status_code == 502
    assert wechat_mock.call_count == 1


def test_wechat_http_400_with_errcode_40029_still_maps_to_400(client, wechat_mock):
    """errcode mapping does not depend on the upstream HTTP status: a proxy
    surfacing errcode 40029 with HTTP 400 must still yield 400 WX_CODE_INVALID."""
    wechat_mock.respond(status_code=400, json={"errcode": 40029, "errmsg": "invalid code"})
    resp = client.post("/api/mini/auth/login", json={"code": "bad-code"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "WX_CODE_INVALID"
