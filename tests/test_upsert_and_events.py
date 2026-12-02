"""Upsert by (org_id, openid), last_login_at, mini_login_events audit."""
import jwt as pyjwt
from sqlalchemy import select

from app.models import MiniLoginEvent, MiniUser
from tests.helpers import mock_success


def test_upsert_creates_then_updates_same_row(client, wechat_mock, settings, db_session):
    mock_success(wechat_mock)
    r1 = client.post("/api/mini/auth/login", json={"code": "code-a"})
    assert r1.status_code == 200
    sub1 = pyjwt.decode(r1.json()["token"], settings.jwt_secret, algorithms=["HS256"])

    users = db_session.execute(select(MiniUser)).scalars().all()
    assert len(users) == 1
    user = users[0]
    assert user.openid == "oX-fabricated-openid-0001"
    assert user.unionid == "uX-fabricated-unionid-0001"
    assert user.last_login_at is not None
    first_last_login = user.last_login_at

    r2 = client.post("/api/mini/auth/login", json={"code": "code-b"})  # same openid, new code
    assert r2.status_code == 200
    sub2 = pyjwt.decode(r2.json()["token"], settings.jwt_secret, algorithms=["HS256"])

    db_session.expire_all()
    users = db_session.execute(select(MiniUser)).scalars().all()
    assert len(users) == 1  # upsert, not duplicate insert
    assert sub1["sub"] == sub2["sub"] == str(users[0].id)
    assert users[0].last_login_at >= first_last_login

    events = db_session.execute(
        select(MiniLoginEvent).where(MiniLoginEvent.outcome == "success")
    ).scalars().all()
    assert len(events) == 2
    assert all(e.mini_user_id == users[0].id for e in events)


def test_failure_paths_write_audit_events(client, wechat_mock, db_session):
    from tests.helpers import mock_errcode

    mock_errcode(wechat_mock, 40029)
    client.post("/api/mini/auth/login", json={"code": "bad"})
    events = db_session.execute(
        select(MiniLoginEvent).where(MiniLoginEvent.outcome == "wx_code_invalid")
    ).scalars().all()
    assert len(events) == 1
    assert events[0].mini_user_id is None


def test_unified_audit_columns_exist(settings):
    """Unified technical convention: every business table carries
    id (UUID), org_id, site_id, created_at, created_by, updated_at, deleted_at."""
    from sqlalchemy import text as sqltext

    from app.db import get_engine

    expected = {"id", "org_id", "site_id", "created_at", "created_by", "updated_at", "deleted_at"}
    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        for table in ("mini_users", "mini_login_events"):
            cols = {row[0] for row in conn.execute(
                sqltext("SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
                {"t": table},
            )}
            missing = expected - cols
            assert not missing, f"{table} missing unified columns: {missing}"


def test_soft_deleted_user_is_revived_not_500(client, wechat_mock, settings, db_session):
    """A soft-deleted (org_id, openid) row must be revived by the upsert —
    a plain select-then-insert would hit the unique index and 500."""
    from sqlalchemy import text as sqltext

    from app.db import get_engine

    mock_success(wechat_mock)
    assert client.post("/api/mini/auth/login", json={"code": "code-a"}).status_code == 200
    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        conn.execute(sqltext("UPDATE mini_users SET deleted_at = now()"))
        conn.commit()
    resp = client.post("/api/mini/auth/login", json={"code": "code-b"})
    assert resp.status_code == 200, resp.text  # no 500 from unique-index conflict
    db_session.expire_all()
    users = db_session.execute(select(MiniUser)).scalars().all()
    assert len(users) == 1
    assert users[0].deleted_at is None
