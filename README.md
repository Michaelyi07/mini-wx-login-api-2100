# Mini Program Auth API — wx.login code exchange & session token issuance

`POST /api/mini/auth/login` with body `{"code": "<wx.login code>"}`.

Stack: Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 / Redis.
All configuration and secrets come from environment variables; no secret is
hardcoded anywhere in this repository. All test data is fictional.

## What is inside

| Path | Content |
|---|---|
| `src/app/api/mini_auth.py` | login route (POST /api/mini/auth/login) |
| `src/app/service.py` | login service: limiter → exchange → upsert → AES-GCM Redis → JWT |
| `src/app/wechat.py` | `WechatClient` (jscode2session, single-shot, error mapping) |
| `src/app/crypto.py` | AES-256-GCM session-key encryption |
| `src/app/limiter.py` | Redis fixed-window per-IP limiter (30/min) |
| `src/app/jwt_utils.py` | JWT issuance (2h, sub/org_id/site_id/auth_status/typ=mini) |
| `src/app/models.py` | `mini_users`, `mini_login_events` (unified audit columns) |
| `alembic/` | migration 0001 (both tables, all unified columns) |
| `tests/` | 17 pytest tests (respx-mocked WeChat; real PG16 + Redis) |
| `docs/openapi_snippet.json` | OpenAPI snippet for the login endpoint |
| `scripts/export_openapi.py` | deterministic snippet exporter |
| `verify_gates.py` | per-AC mechanical verification gates |

## Environment variables

| Variable | Purpose | Test value (fabricated) |
|---|---|---|
| `MINI_APPID` | WeChat mini-program app id | `wx1234567890abcdef` |
| `MINI_APP_SECRET` | WeChat app secret | fabricated string |
| `MINI_JWT_SECRET` | HS256 signing key for access tokens | fabricated string |
| `MINI_SESSION_KEY_256` | AES-256 key, exactly 32 characters (UTF-8) | fabricated 32-char string |
| `DATABASE_URL` | SQLAlchemy URL, e.g. `postgresql+psycopg://<user>@<host>:5433/<database>` | required |
| `REDIS_URL` | Redis URL, e.g. `redis://<host>:6379/0` | required |
| `MINI_JWT_TTL_SECONDS` | access token lifetime (default `7200` = 2h) | — |
| `MINI_SK_TTL_SECONDS` | session_key TTL in Redis (default `259200` = 3 days) | — |
| `MINI_WECHAT_TIMEOUT_SECONDS` | upstream timeout budget (default `3`); applied as the httpx per-phase timeout (connect/read/write), the total wall time of a call can therefore slightly exceed it | — |
| `MINI_LOGIN_RATE_LIMIT` | per-IP limit per window (default `30`) | — |
| `MINI_LOGIN_RATE_WINDOW_SECONDS` | limiter window (default `60`) | — |
| `MINI_DEFAULT_ORG_ID` / `MINI_DEFAULT_SITE_ID` | org/site binding for fresh upserts | UUID literals |

## Run

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt        # Windows
# or: python3 -m pip install -r requirements.txt
set PYTHONPATH=src                                    # POSIX: export PYTHONPATH=src
alembic upgrade head                                  # applies migration 0001
uvicorn app.main:app --port 8000
```

In production `WechatClient` calls
`GET https://api.weixin.qq.com/sns/jscode2session` once per request
(single-shot, no retry on timeout/5xx). All tests mock this endpoint with
respx — no test ever reaches the real WeChat API.

## Test

```bash
# requires a real PostgreSQL 16 and a real Redis reachable at DATABASE_URL / REDIS_URL
export DATABASE_URL="postgresql+psycopg://<user>@<pg-host>:5433/<database>"
export REDIS_URL="redis://<redis-host>:6379/0"
pytest tests/ -v
```

The test session applies `alembic upgrade head` automatically (session-scoped
fixture), so a brand-new empty database yields a green suite.

17 tests cover the four acceptance scenarios (success / invalid code 400 /
WeChat frequency 429 / upstream timeout-5xx 502), secret-leakage scans of the
response body and the log stream, the 31st-request-per-IP 429 case, Redis
ciphertext + 3-day TTL assertions, upsert & audit events, the JWT claim
contract, and the unified audit columns of both business tables.

The OpenAPI snippet for the endpoint is exported deterministically:

```bash
python scripts/export_openapi.py > docs/openapi_snippet.json
```

## IAM integration point

The ticket dependency S2-IAM (identity, roles, data scope) is stubbed: token
issuance lives in `src/app/jwt_utils.py::issue_access_token`. If the IAM
module already provides a token utility, replace this single function with the
IAM utility and keep the claim set (`sub=mini_user_id`, `org_id`, `site_id`,
`auth_status`, `typ=mini`, 2h expiry). `auth_status` / `enterprise_role` are
read from `mini_users`, which is where IAM roles will land at integration.
Token verification/decoding on protected endpoints belongs to the IAM ticket
(this ticket only issues the token); the claim contract above is the
integration contract.

Org binding: the mini-program build serves one org by default
(`MINI_DEFAULT_ORG_ID` / `MINI_DEFAULT_SITE_ID`); fresh `(org_id, openid)`
upserts use those values. When the registration/binding ticket lands, the
binding lookup goes here (`src/app/service.py::LoginService.login`, step 3).

## Behavior contract (error mapping, per ticket)

| Upstream condition | HTTP | body `code` |
|---|---|---|
| success | 200 | — |
| WeChat `errcode` 40029 (invalid code) | 400 | `WX_CODE_INVALID` |
| WeChat `errcode` 45011 (frequency) | 429 | `WX_RATE_LIMITED` |
| upstream timeout (>3s) or 5xx | 502 | `WX_UPSTREAM_ERROR` (no retry) |
| >30 logins/min from one IP | 429 | `RATE_LIMITED` (checked before any upstream call) |
| request body without `code` | 422 | `VALIDATION_ERROR` (same `{code, message}` shape) |

Response body on success is exactly `{token, expires_in, auth_status,
enterprise_role}` (Pydantic `extra="forbid"`) — `session_key` and `openid`
cannot appear in any response; a structlog processor redacts those keys in
logs as defense in depth. `session_key` is stored AES-256-GCM encrypted at
`mini:sk:{mini_user_id}` with a 3-day TTL.
## Note on `evidence/`

`evidence/` holds locally captured verification outputs (raw pytest output,
gates output, DB column checks). Everything under it is committed except
`solution_text.txt` (the working draft of the submission body) and
`precheck_result_*.json` (platform dry-run responses), which stay local.
