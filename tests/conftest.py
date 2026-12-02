"""Shared pytest fixtures.

Environment is fully fabricated. WeChat is mocked with respx for every test
(no test ever reaches the real WeChat API). PostgreSQL 16 and Redis are real
local services required by the ticket (AC3/AC4 assert against the real Redis).
"""
import os
import sys
from pathlib import Path

# make src/ importable regardless of pytest invocation directory
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

# fabricated WeChat credentials (no real credentials anywhere); infrastructure
# endpoints (DATABASE_URL / REDIS_URL) must be provided via the environment
os.environ.setdefault("MINI_APPID", "wx1234567890abcdef")
os.environ.setdefault("MINI_APP_SECRET", "fabricated-app-secret-0123456789abcdef")
os.environ.setdefault("MINI_JWT_SECRET", "fabricated-jwt-secret-0123456789abcdef0123456789abcdef")
os.environ.setdefault("MINI_SESSION_KEY_256", "fabricatedsessionkey0123456789ab")  # exactly 32 chars -> 32 bytes

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def settings():
    from app.config import Settings
    return Settings()


@pytest.fixture(scope="session", autouse=True)
def _migrated_database(settings):
    """Apply migrations once per test session, so a brand-new empty database
    yields a green suite (no dependence on external/manual migration steps)."""
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parents[1]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(cfg, "head")
    yield


@pytest.fixture()
def db_session(settings):
    from app.db import get_engine
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM mini_login_events"))
        conn.execute(text("DELETE FROM mini_users"))
        conn.commit()

    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


@pytest.fixture()
def redis_client(settings):
    import redis as redis_lib
    client = redis_lib.Redis.from_url(settings.redis_url, decode_responses=False, protocol=2)
    client.flushdb()
    yield client
    client.flushdb()


@pytest.fixture()
def wechat_mock():
    """respx router; tests add their own routes. Asserts nothing leaked to network."""
    import respx
    from app.wechat import WX_JSCODE2SESSION_URL

    with respx.mock(base_url="https://api.weixin.qq.com") as mock:
        route = mock.get("/sns/jscode2session")
        yield route


@pytest.fixture()
def service(settings, db_session, redis_client, wechat_mock):
    from app.limiter import RateLimiter
    from app.service import LoginService
    from app.wechat import WechatClient

    wechat = WechatClient(settings.mini_appid, settings.mini_app_secret, settings.wechat_timeout_seconds)
    limiter = RateLimiter(redis_client, settings.login_rate_limit, settings.login_rate_window_seconds)
    return LoginService(settings, db_session, redis_client, wechat, limiter)


@pytest.fixture()
def client(settings):
    """TestClient over the real app factory (route wiring under test)."""
    import redis as redis_lib
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    redis_lib.Redis.from_url(settings.redis_url, protocol=2).flushdb()  # clean limiter/session keys per test
    with TestClient(app) as tc:
        yield tc
