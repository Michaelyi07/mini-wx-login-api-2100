# VERIFICATION — wx.login code exchange & session token API

All commands below were run for real; the outputs are the raw captured text
(local absolute path prefixes in captured outputs are replaced with
`<repo-root>` / `python` / `psql`, and infrastructure hosts are referenced via
`PGHOST` / `DATABASE_URL` / `REDIS_URL`, for anonymization only — nothing
else altered).
Environment (precise versions):

| Component | Version | Where |
|---|---|---|
| OS | Windows (win32, bash shell) | local machine |
| Python | 3.13.14 (dedicated venv) | `python -m venv` |
| PostgreSQL | 16.9 (Visual C++ build 1943, 64-bit) | local instance on port 5433 (`PGHOST`), database `mini2100` |
| Redis | 5.0.14.1 (standalone) | local instance on port 6390 (`REDIS_URL`) |
| fastapi 0.165.0 / SQLAlchemy 2.1.9 / alembic 1.20.1 / psycopg 3.3.9 / redis-py 8.2.0 / PyJWT 2.15.1 / cryptography 51.0.0 / structlog 26.1.0 / httpx 0.29.0 / respx 0.23.1 / pytest 9.2.0 | pinned in `requirements.txt` | |

WeChat is mocked with respx in every test (per ticket: no real WeChat access).
PostgreSQL and Redis are real local services — AC3/AC4 assert against the
real Redis, and migrations run against the real PostgreSQL 16.

## 1. Fresh empty database → full suite green (migration is part of the test session)

The tables were dropped, leaving an empty database, and the full test suite
was run immediately — the session-scoped fixture applies `alembic upgrade
head` automatically:

```
$ psql -h "$PGHOST" -p 5433 -U postgres -d mini2100 \
    -c "DROP TABLE IF EXISTS mini_login_events; DROP TABLE IF EXISTS mini_users; DROP TABLE IF EXISTS alembic_version;"
DROP TABLE
DROP TABLE
DROP TABLE

$ DATABASE_URL=postgresql+psycopg://postgres@$PGHOST:5433/mini2100 \
  REDIS_URL=redis://$REDIS_HOST:6390/0 \
  python -m pytest tests/ -v
...
tests/test_upsert_and_events.py::test_soft_deleted_user_is_revived_not_500 PASSED [100%]

============================= 20 passed in 14.42s =============================
```

(For the deterministic migration run alone, the equivalent command is
`DATABASE_URL=... PYTHONPATH=src python -m alembic upgrade head` →
`INFO [alembic.runtime.migration] Running upgrade -> 0001, init mini_users and mini_login_events`.)

Column check (information_schema, both tables):

```
 mini_users:       id, org_id, site_id, openid, unionid, auth_status, enterprise_role,
                   last_login_at, created_at, created_by, updated_at, deleted_at
 mini_login_events: id, org_id, site_id, mini_user_id, outcome, client_ip, detail,
                   created_at, created_by, updated_at, deleted_at
```

Unified audit columns `id (UUID), org_id, site_id, created_at, created_by,
updated_at, deleted_at` are present on both business tables.
Full raw outputs: `evidence/pg_fresh_drop.txt`, `evidence/pytest_full_v.txt`,
`evidence/pg_columns.txt`.

## 2. Full test suite (20 tests, all passed)

```
$ python -m pytest tests/ -v
...
tests/test_jwt_claims.py::test_claims_and_ttl PASSED                     [  5%]
tests/test_jwt_claims.py::test_expired_token_rejected PASSED             [ 10%]
tests/test_login_scenarios.py::test_login_success_returns_token_and_claims PASSED [ 15%]
tests/test_login_scenarios.py::test_invalid_code_returns_400_wx_code_invalid PASSED [ 20%]
tests/test_login_scenarios.py::test_wechat_rate_limit_returns_429 PASSED [ 25%]
tests/test_login_scenarios.py::test_wechat_timeout_returns_502_no_retry PASSED [ 30%]
tests/test_login_scenarios.py::test_wechat_5xx_returns_502_no_retry PASSED [ 35%]
tests/test_login_scenarios.py::test_wechat_http_400_with_errcode_40029_still_maps_to_400 PASSED [ 40%]
tests/test_rate_limit.py::test_31st_request_from_same_ip_returns_429 PASSED [ 45%]
tests/test_rate_limit.py::test_window_resets_after_ttl PASSED            [ 50%]
tests/test_rate_limit.py::test_limiter_key_and_ttl_shape PASSED          [ 55%]
tests/test_rate_limit.py::test_client_supplied_forwarded_headers_do_not_rotate_the_bucket PASSED [ 60%]
tests/test_secret_leakage.py::test_no_secret_in_response_body_or_logs PASSED [ 65%]
tests/test_secret_leakage.py::test_redaction_processor_rewrites_even_if_logged PASSED [ 70%]
tests/test_session_key_security.py::test_session_key_is_ciphertext_with_3day_ttl PASSED [ 75%]
tests/test_session_key_security.py::test_ciphertext_differs_on_every_write PASSED [ 80%]
tests/test_upsert_and_events.py::test_upsert_creates_then_updates_same_row PASSED [ 85%]
tests/test_upsert_and_events.py::test_failure_paths_write_audit_events PASSED [ 90%]
tests/test_upsert_and_events.py::test_unified_audit_columns_exist PASSED [ 95%]
tests/test_upsert_and_events.py::test_soft_deleted_user_is_revived_not_500 PASSED [100%]

============================= 20 passed in 14.42s ==============================
```

## 3. Per-AC verification gates (real subprocess pytest runs)

```
$ python verify_gates.py
============================================================
[PASS] AC1 four login scenarios (200/400/429/502, no-retry asserted)
       6 passed in 4.79s
[PASS] AC2 secret-leakage scan of response body + log stream
       2 passed in 4.64s
[PASS] AC3 31st request per-IP 429 + TTL window reset (real Redis)
       4 passed in 12.58s
[PASS] AC4 Redis ciphertext + round-trip + TTL 3 days (real Redis)
       2 passed in 5.18s
[PASS] SCOPE upsert (org_id,openid) + last_login_at + mini_login_events + unified columns
       4 passed in 3.90s
[PASS] SCOPE JWT claims sub/org_id/site_id/auth_status/typ=mini, 2h
       2 passed in 1.56s
============================================================
ALL GATES: PASS

$ echo $?          # exit code of verify_gates.py
0
```

## 4. Acceptance-criteria mapping (how to check each)

| # | Acceptance criterion | Tests |
|---|---|---|
| 1 | pytest covers successful login, invalid code 400, WeChat rate limit 429, WeChat timeout 502 — all passed | `test_login_scenarios.py` 6 tests (respx mocks; timeout/5xx tests additionally assert `route.call_count == 1`, i.e. no retry; one test pins that the errcode mapping does not depend on the upstream HTTP status) |
| 2 | session_key and openid appear in neither the response body nor the logs | `test_secret_leakage.py`: recursive scan of the parsed response (keys + values), the decoded JWT claims, and the captured stdout log stream (JSON records), plus a direct unit test of the redaction processor |
| 3 | The 31st login request from the same IP returns 429 | `test_rate_limit.py::test_31st_request_from_same_ip_returns_429` drives 31 real requests through the API against the real Redis; also asserts the limiter rejects before any upstream call (30 WeChat calls total) and that the window resets after TTL; `test_client_supplied_forwarded_headers_do_not_rotate_the_bucket` pins that rotating client-supplied X-Forwarded-For headers cannot mint new buckets (limiter keys on the socket peer address only) |
| 4 | session_key stored in Redis is ciphertext with a TTL of 3 days | `test_session_key_security.py`: reads the raw Redis value, asserts it differs from the plaintext session_key, decrypts the AES-256-GCM blob back with the application key, asserts `ttl` in [259190, 259200], and asserts two writes of the same plaintext produce different ciphertexts |
