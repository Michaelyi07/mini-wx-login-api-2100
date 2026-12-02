"""Login service: upstream exchange, upsert, session-key storage, token issue.

Flow (POST /api/mini/auth/login, body {code}):
  1. per-IP fixed-window rate limit (mini:login:{ip}, 30/min) -> 429 RATE_LIMITED
  2. WechatClient.jscode2session (mocked by respx in tests; single-shot)
  3. upsert mini_users by (org_id, openid), touch last_login_at
  4. AES-GCM encrypt session_key -> Redis mini:sk:{mini_user_id}, TTL 3 days
  5. write mini_login_events audit row
  6. issue JWT (2h) and return {token, expires_in, auth_status, enterprise_role}

session_key and openid never enter any response body or log record.
"""
import uuid

import redis
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .config import Settings
from .crypto import encrypt_session_key
from .jwt_utils import issue_access_token
from .logging_setup import get_logger
from .models import MiniLoginEvent, MiniUser, utcnow
from .wechat import WechatClient, WechatError

log = get_logger("mini-auth.login")


class LoginError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class LoginService:
    def __init__(self, settings: Settings, db: Session, redis_client: redis.Redis,
                 wechat: WechatClient, limiter) -> None:
        self.settings = settings
        self.db = db
        self.redis = redis_client
        self.wechat = wechat
        self.limiter = limiter

    def login(self, code: str, client_ip: str) -> dict:
        # 1) per-IP rate limit, before any upstream call. Rejected requests
        #    return 429 immediately without touching the database (a rejected
        #    login must not amplify load into a DB write per request).
        if not self.limiter.check(client_ip):
            raise LoginError(429, "RATE_LIMITED", "too many login requests from this IP")

        # 2) WeChat exchange (single-shot)
        try:
            result = self.wechat.jscode2session(code)
        except WechatError as exc:
            self._record_event(None, {"WX_CODE_INVALID": "wx_code_invalid",
                                      "WX_RATE_LIMITED": "wx_rate_limited"}.get(exc.code, "wx_upstream_error"),
                               client_ip, exc.code)
            raise LoginError(exc.status, exc.code, exc.message)

        # 3) atomic upsert by (org_id, openid) — ON CONFLICT also revives a
        #    soft-deleted row (deleted_at cleared), so a soft-deleted member
        #    can log in again instead of hitting the unique index.
        org_id = uuid.UUID(self.settings.default_org_id)
        site_id = uuid.UUID(self.settings.default_site_id)
        now = utcnow()
        stmt = (
            pg_insert(MiniUser)
            .values(org_id=org_id, site_id=site_id, openid=result.openid,
                    unionid=result.unionid, created_by="mini-login",
                    last_login_at=now, updated_at=now)
            .on_conflict_do_update(
                index_elements=["org_id", "openid"],
                set_={"unionid": func.coalesce(pg_insert(MiniUser).excluded.unionid, MiniUser.unionid),
                      "last_login_at": now,
                      "updated_at": now,
                      "deleted_at": None},
            )
            .returning(MiniUser.id, MiniUser.org_id, MiniUser.site_id,
                       MiniUser.auth_status, MiniUser.enterprise_role)
        )
        row = self.db.execute(stmt).one()

        # 4) AES-GCM session_key -> Redis, TTL 3 days (key cleaned up if the
        #    DB transaction fails, so no orphan ciphertext remains)
        key32 = self.settings.session_key_256.encode("utf-8")
        blob = encrypt_session_key(key32, result.session_key)
        sk_key = f"mini:sk:{row.id}"
        self.redis.set(sk_key, blob, ex=self.settings.sk_ttl_seconds)

        # 5) audit event, then the single transaction commit
        self._record_event(row.id, "success", client_ip, None)
        try:
            self.db.commit()
        except Exception:
            self.redis.delete(sk_key)
            self.db.rollback()
            raise

        # 6) token (no secrets in claims or logs)
        token, expires_in = issue_access_token(
            self.settings.jwt_secret, str(row.id), str(row.org_id), str(row.site_id),
            row.auth_status, self.settings.jwt_ttl_seconds,
        )
        log.info("mini login ok", mini_user_id=str(row.id))
        return {
            "token": token,
            "expires_in": expires_in,
            "auth_status": row.auth_status,
            "enterprise_role": row.enterprise_role,
        }

    def _record_event(self, mini_user_id: uuid.UUID | None, outcome: str,
                      client_ip: str, detail: str | None) -> None:
        if mini_user_id is None:
            # rate-limited / upstream failures before user resolution: still audit
            org_id = uuid.UUID(self.settings.default_org_id)
            site_id = uuid.UUID(self.settings.default_site_id)
        else:
            user = self.db.get(MiniUser, mini_user_id)
            org_id, site_id = user.org_id, user.site_id
        self.db.add(MiniLoginEvent(
            org_id=org_id, site_id=site_id, mini_user_id=mini_user_id,
            outcome=outcome, client_ip=client_ip, detail=detail, created_by="mini-login",
        ))
        self.db.flush()
        self.db.commit()
