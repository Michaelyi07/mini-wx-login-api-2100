"""FastAPI router for the mini-program login endpoint."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import new_session
from ..limiter import RateLimiter
from ..schemas import LoginRequest, LoginResponse
from ..service import LoginError, LoginService
from ..wechat import WechatClient

router = APIRouter(prefix="/api/mini/auth", tags=["mini-auth"])

_settings = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def get_login_service(request: Request) -> LoginService:
    settings = get_settings()
    import redis as redis_lib

    from ..db import get_session_factory
    from ..limiter import RateLimiter
    from ..wechat import WechatClient as WC

    db = get_session_factory(settings.database_url)()
    redis_client = redis_lib.Redis.from_url(settings.redis_url, decode_responses=False, protocol=2)
    wechat = WC(settings.mini_appid, settings.mini_app_secret, settings.wechat_timeout_seconds)
    limiter = RateLimiter(redis_client, settings.login_rate_limit, settings.login_rate_window_seconds)
    request.state.db_session = db
    return LoginService(settings, db, redis_client, wechat, limiter)


@router.post("/login", response_model=LoginResponse, responses={
    400: {"description": "WeChat errcode 40029 -> WX_CODE_INVALID"},
    429: {"description": "per-IP rate limit or WeChat 45011"},
    502: {"description": "WeChat upstream timeout or 5xx (no retry)"},
})
def mini_login(payload: LoginRequest, request: Request,
               service: LoginService = Depends(get_login_service)):
    client_ip = request.client.host if request.client else "unknown"
    try:
        result = service.login(payload.code, client_ip)
        return LoginResponse(**result)
    except LoginError as exc:
        # audit rows for upstream failures were committed by the service;
        # the request session itself has nothing pending -> safe to discard
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})
    finally:
        session = getattr(request.state, "db_session", None)
        if session is not None:
            try:
                session.rollback()
            finally:
                session.close()
