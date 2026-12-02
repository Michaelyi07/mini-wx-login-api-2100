"""AC4 — session_key stored in Redis is ciphertext with a 3-day TTL."""
import jwt as pyjwt

from app.crypto import decrypt_session_key
from tests.helpers import SUCCESS_PAYLOAD, mock_success


def _login_and_get_user_id(client, wechat_mock, settings):
    mock_success(wechat_mock)
    resp = client.post("/api/mini/auth/login", json={"code": "good-code-1"})
    assert resp.status_code == 200
    claims = pyjwt.decode(resp.json()["token"], settings.jwt_secret, algorithms=["HS256"])
    return claims["sub"]


def test_session_key_is_ciphertext_with_3day_ttl(client, wechat_mock, settings, redis_client):
    user_id = _login_and_get_user_id(client, wechat_mock, settings)
    key = f"mini:sk:{user_id}"
    raw = redis_client.get(key)
    assert raw is not None
    # NOT the plaintext: AES-GCM ciphertext bytes differ from the session_key string
    assert raw != SUCCESS_PAYLOAD["session_key"].encode("utf-8")
    assert SUCCESS_PAYLOAD["session_key"].encode("utf-8") not in raw
    # TTL is 3 days (259200s); a few clock ticks may elapse between set and read
    ttl = redis_client.ttl(key)
    assert 259190 <= ttl <= 259200, f"TTL={ttl}"
    # round-trip with the application key
    key32 = settings.session_key_256.encode("utf-8")
    assert decrypt_session_key(key32, raw) == SUCCESS_PAYLOAD["session_key"]


def test_ciphertext_differs_on_every_write(client, wechat_mock, settings, redis_client):
    # fresh state for a second login of the same user
    first = _login_and_get_user_id(client, wechat_mock, settings)
    blob1 = redis_client.get(f"mini:sk:{first}")
    from sqlalchemy import text as sqltext

    from app.db import get_engine

    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        conn.execute(sqltext("DELETE FROM mini_login_events"))
        conn.execute(sqltext("DELETE FROM mini_users"))
        conn.commit()
    redis_client.flushdb()
    second = _login_and_get_user_id(client, wechat_mock, settings)
    blob2 = redis_client.get(f"mini:sk:{second}")
    assert blob1 != blob2  # random nonce -> different ciphertext for same plaintext
