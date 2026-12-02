"""Environment-only configuration. No secret is ever hardcoded."""
import os


class Settings:
    """All values read from environment variables (see README for the full list)."""

    def __init__(self) -> None:
        # WeChat mini-program credentials (fabricated in tests)
        self.mini_appid: str = os.environ["MINI_APPID"]
        self.mini_app_secret: str = os.environ["MINI_APP_SECRET"]
        # JWT signing secret (HS256)
        self.jwt_secret: str = os.environ["MINI_JWT_SECRET"]
        # AES-256 key for session_key encryption: must be exactly 32 characters
        # (encoded UTF-8 -> 32 bytes -> AES-256).
        self.session_key_256: str = os.environ["MINI_SESSION_KEY_256"]
        if len(self.session_key_256.encode("utf-8")) != 32:
            raise ValueError("MINI_SESSION_KEY_256 must be exactly 32 bytes (UTF-8)")

        # Infrastructure (no baked-in defaults: infrastructure endpoints are
        # deployment-specific and always come from the environment)
        self.database_url: str = os.environ["DATABASE_URL"]
        self.redis_url: str = os.environ["REDIS_URL"]

        # Token / cache lifetimes
        self.jwt_ttl_seconds: int = int(os.environ.get("MINI_JWT_TTL_SECONDS", "7200"))  # 2h
        self.sk_ttl_seconds: int = int(os.environ.get("MINI_SK_TTL_SECONDS", "259200"))  # 3 days
        self.wechat_timeout_seconds: float = float(os.environ.get("MINI_WECHAT_TIMEOUT_SECONDS", "3"))

        # Login rate limiter: 30 requests / minute / IP
        self.login_rate_limit: int = int(os.environ.get("MINI_LOGIN_RATE_LIMIT", "30"))
        self.login_rate_window_seconds: int = int(os.environ.get("MINI_LOGIN_RATE_WINDOW_SECONDS", "60"))

        # Org binding: a mini-program build serves one org by default. When no
        # binding row exists for a fresh (org_id, openid), the login upserts
        # under this org. See README "IAM / org binding integration point".
        self.default_org_id: str = os.environ.get("MINI_DEFAULT_ORG_ID", "00000000-0000-0000-0000-000000000001")
        self.default_site_id: str = os.environ.get("MINI_DEFAULT_SITE_ID", "00000000-0000-0000-0000-000000000002")
