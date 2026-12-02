"""AC3 — the 31st login request from the same IP within a minute returns 429."""
import redis as redis_lib

from app.config import Settings
from app.limiter import RateLimiter
from tests.helpers import mock_success


def test_31st_request_from_same_ip_returns_429(client, wechat_mock):
    mock_success(wechat_mock)
    statuses = []
    for i in range(31):
        resp = client.post("/api/mini/auth/login", json={"code": f"code-{i}"})
        statuses.append(resp.status_code)
    # requests 1..30 pass, the 31st is rate limited
    assert statuses[:30] == [200] * 30, statuses
    assert statuses[30] == 429
    body = client.post("/api/mini/auth/login", json={"code": "code-31"}).json()
    assert body["code"] == "RATE_LIMITED"
    # the limiter rejects before any upstream call: exactly 30 WeChat calls happened
    assert wechat_mock.call_count == 30


def test_window_resets_after_ttl(redis_client, settings):
    """Real-Redis TTL expiry: a fresh window admits new requests."""
    limiter = RateLimiter(redis_client, limit=2, window_seconds=1)
    ip = "203.0.113.9"
    assert limiter.check(ip) is True
    assert limiter.check(ip) is True
    assert limiter.check(ip) is False  # over limit
    import time
    time.sleep(1.1)  # TTL (1s) elapses -> window resets
    assert limiter.check(ip) is True


def test_limiter_key_and_ttl_shape(redis_client):
    limiter = RateLimiter(redis_client, limit=30, window_seconds=60)
    limiter.check("198.51.100.7")
    raw = redis_client.get("mini:login:198.51.100.7")
    assert raw == b"1"
    ttl = redis_client.ttl("mini:login:198.51.100.7")
    assert 1 <= ttl <= 60


def test_client_supplied_forwarded_headers_do_not_rotate_the_bucket(client, wechat_mock):
    """The limiter keys on the socket peer address (request.client.host), never
    on client-supplied headers — rotating X-Forwarded-For cannot mint new buckets."""
    from tests.helpers import mock_errcode

    mock_errcode(wechat_mock, 40029)
    for i in range(30):
        resp = client.post("/api/mini/auth/login", json={"code": f"c-{i}"},
                           headers={"X-Forwarded-For": f"10.0.0.{i}"})
        assert resp.status_code == 400  # mapped upstream error, never a fresh bucket
    # the peer-IP bucket is exhausted (30 requests from one socket peer): 429
    resp = client.post("/api/mini/auth/login", json={"code": "c-late"},
                       headers={"X-Forwarded-For": "10.9.9.9"})
    assert resp.status_code == 429
    assert resp.json()["code"] == "RATE_LIMITED"
