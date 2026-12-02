# -*- coding: utf-8 -*-
import io
p = 'solution_text.txt'
s = io.open(p, encoding='utf-8').read()
rep = [
("- README.md \u2014 run/test instructions, environment variable table, IAM integration point\n- VERIFICATION.md \u2014 full verification record (reproduced below)\n- docs/openapi_snippet.json \u2014 OpenAPI snippet exported from app.openapi()\n- verify_gates.py \u2014 one subprocess pytest run per criterion, exit 0 = all pass\n- requirements.txt \u2014 pinned dependency versions",
 "- README.md (run/test instructions, environment variable table, IAM integration point), VERIFICATION.md (verification record, reproduced below), docs/openapi_snippet.json (exported from app.openapi()), verify_gates.py (one subprocess pytest run per criterion, exit 0 = all pass), requirements.txt (pinned dependency versions)"),
("- src/app/limiter.py \u2014 Redis fixed-window per-IP limiter (30 requests / 60 seconds), INCR + EXPIRE executed as one Lua script so the window key can never lose its TTL",
 "- src/app/limiter.py \u2014 Redis fixed-window per-IP limiter (30 req / 60 s), INCR + EXPIRE as one Lua script so the key never loses its TTL"),
("- src/app/crypto.py \u2014 AES-256-GCM encrypt/decrypt for session keys (12-byte random nonce per write)",
 "- src/app/crypto.py \u2014 AES-256-GCM encrypt/decrypt for session keys (random 12-byte nonce per write)"),
("""src/app/wechat.py \u2014 error mapping, single-shot:
    try:
        resp = httpx.get(WX_JSCODE2SESSION_URL, params=params, timeout=self._timeout_seconds)
    except httpx.TimeoutException:
        raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream timeout")
    except httpx.HTTPError:
        raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream unreachable")
    if resp.status_code >= 500:
        raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream 5xx")
    try:
        payload = resp.json()
    except ValueError:
        raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream returned a non-JSON response")
    errcode = payload.get("errcode", 0)
    if errcode == WX_ERR_INVALID_CODE:      # 40029
        raise WechatError(400, "WX_CODE_INVALID", "invalid js_code")
    if errcode == WX_ERR_FREQUENCY:         # 45011
        raise WechatError(429, "WX_RATE_LIMITED", "WeChat frequency limit")""",
 """src/app/wechat.py \u2014 single-shot; errcode in the body is mapped first regardless of the upstream HTTP status:
    resp = httpx.get(WX_JSCODE2SESSION_URL, params=params, timeout=self._timeout_seconds)  # TimeoutException/HTTPError -> WechatError(502, ...)
    payload = resp.json()  # ValueError -> WechatError(502, ...) (non-JSON gateway page)
    errcode = payload.get("errcode", 0)
    if errcode == WX_ERR_INVALID_CODE:    # 40029
        raise WechatError(400, "WX_CODE_INVALID", "invalid js_code")
    if errcode == WX_ERR_FREQUENCY:       # 45011
        raise WechatError(429, "WX_RATE_LIMITED", "WeChat frequency limit")
    if resp.status_code >= 500 or errcode != 0 or "openid" not in payload:
        raise WechatError(502, "WX_UPSTREAM_ERROR", f"unexpected WeChat response errcode={errcode}")"""),
("""        stmt = (
            pg_insert(MiniUser)
            .values(org_id=org_id, site_id=site_id, openid=result.openid,
                    unionid=result.unionid, created_by="mini-login",
                    last_login_at=now, updated_at=now)
            .on_conflict_do_update(
                index_elements=["org_id", "openid"],
                set_={"unionid": func.coalesce(pg_insert(MiniUser).excluded.unionid, MiniUser.unionid),
                      "last_login_at": now, "updated_at": now, "deleted_at": None},
            )
            .returning(MiniUser.id, MiniUser.org_id, MiniUser.site_id,
                       MiniUser.auth_status, MiniUser.enterprise_role)
        )
        row = self.db.execute(stmt).one()""",
 """        stmt = (
            pg_insert(MiniUser)
            .values(org_id=org_id, site_id=site_id, openid=result.openid, unionid=result.unionid,
                    created_by="mini-login", last_login_at=now, updated_at=now)
            .on_conflict_do_update(
                index_elements=["org_id", "openid"],
                set_={"unionid": func.coalesce(pg_insert(MiniUser).excluded.unionid, MiniUser.unionid),
                      "last_login_at": now, "updated_at": now, "deleted_at": None})
            .returning(MiniUser.id, MiniUser.org_id, MiniUser.site_id,
                       MiniUser.auth_status, MiniUser.enterprise_role))
        row = self.db.execute(stmt).one()"""),
("Fresh-database reproducibility \u2014 both tables and the alembic bookkeeping table were dropped and the full suite was run immediately; the test session applies alembic upgrade head automatically (session-scoped fixture):",
 "Fresh-database reproducibility \u2014 both tables and the alembic bookkeeping table were dropped, then the full suite ran immediately; the session fixture applies alembic upgrade head automatically:"),
("IAM INTEGRATION POINT (per ticket: reuse the IAM token utility when it exists): issuance is isolated in one function, src/app/jwt_utils.py issue_access_token; replacing it with the IAM utility while keeping the claim set is the whole integration. auth_status / enterprise_role are read from mini_users, where IAM roles land at integration time. Token verification on protected endpoints belongs to the IAM ticket; the claim contract above is the integration contract. Org/site binding for fresh upserts comes from MINI_DEFAULT_ORG_ID / MINI_DEFAULT_SITE_ID environment variables (README.md).",
 "IAM INTEGRATION POINT (per ticket: reuse the IAM token utility when it exists): issuance is isolated in one function, src/app/jwt_utils.py issue_access_token; replacing it with the IAM utility while keeping the claim set is the whole integration. auth_status / enterprise_role come from mini_users (IAM roles land there at integration). Token verification on protected endpoints belongs to the IAM ticket; the claim contract above is the integration contract. Org/site binding for fresh upserts comes from MINI_DEFAULT_ORG_ID / MINI_DEFAULT_SITE_ID (README.md)."),
]
for a, b in rep:
    assert a in s, 'MISS: ' + a[:70]
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8').write(s)
print('chars:', len(s))
