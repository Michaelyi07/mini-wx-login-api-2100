"""JWT access token issuance (HS256, 2h).

Claims: sub=mini_user_id, org_id, site_id, auth_status, typ='mini'.
Signing key comes from env MINI_JWT_SECRET (never hardcoded).

IAM integration point: if the IAM module (S2-IAM) already exposes a token
utility, swap `issue_access_token` for that utility and keep the claim set;
see README "IAM integration point".
"""
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt


def issue_access_token(secret: str, mini_user_id: str, org_id: str, site_id: str,
                       auth_status: str, ttl_seconds: int) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    claims: dict[str, Any] = {
        "sub": mini_user_id,
        "org_id": org_id,
        "site_id": site_id,
        "auth_status": auth_status,
        "typ": "mini",
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
    }
    token = jwt.encode(claims, secret, algorithm="HS256")
    return token, ttl_seconds
