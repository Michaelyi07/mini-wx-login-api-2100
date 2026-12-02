"""WechatClient — the only place that talks to WeChat's jscode2session.

Error mapping (per ticket):
  WeChat errcode 40029 (invalid code)  -> HTTP 400, body code WX_CODE_INVALID
  WeChat errcode 45011 (frequency)     -> HTTP 429, body code WX_RATE_LIMITED
  upstream timeout (>3s) or HTTP 5xx   -> HTTP 502, body code WX_UPSTREAM_ERROR
No retry is attempted (single-shot policy).
"""
import httpx

WX_JSCODE2SESSION_URL = "https://api.weixin.qq.com/sns/jscode2session"

WX_ERR_INVALID_CODE = 40029
WX_ERR_FREQUENCY = 45011


class WechatError(Exception):
    """Raised when the upstream exchange fails; carries the HTTP mapping."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class WechatCodeExchangeResult:
    __slots__ = ("openid", "unionid", "session_key")

    def __init__(self, openid: str, unionid: str | None, session_key: str) -> None:
        self.openid = openid
        self.unionid = unionid
        self.session_key = session_key


class WechatClient:
    def __init__(self, appid: str, app_secret: str, timeout_seconds: float = 3.0) -> None:
        self._appid = appid
        self._app_secret = app_secret
        self._timeout_seconds = timeout_seconds

    def jscode2session(self, js_code: str) -> WechatCodeExchangeResult:
        """Single-shot exchange. Raises WechatError with HTTP-mapped fields."""
        params = {
            "appid": self._appid,
            "secret": self._app_secret,
            "js_code": js_code,
            "grant_type": "authorization_code",
        }
        try:
            resp = httpx.get(WX_JSCODE2SESSION_URL, params=params, timeout=self._timeout_seconds)
        except httpx.TimeoutException:
            # upstream timeout -> 502, single-shot, no retry
            raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream timeout")
        except httpx.HTTPError:
            raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream unreachable")

        try:
            payload = resp.json()
        except ValueError:
            # non-JSON upstream answer (gateway error page etc.) -> upstream fault
            raise WechatError(502, "WX_UPSTREAM_ERROR", "WeChat upstream returned a non-JSON response")

        # WeChat signals business errors with errcode in the body; some proxy
        # setups surface them with non-200 HTTP statuses, so errcode is mapped
        # first regardless of the HTTP status code.
        errcode = payload.get("errcode", 0)
        if errcode == WX_ERR_INVALID_CODE:
            raise WechatError(400, "WX_CODE_INVALID", "invalid js_code")
        if errcode == WX_ERR_FREQUENCY:
            raise WechatError(429, "WX_RATE_LIMITED", "WeChat frequency limit")
        if resp.status_code >= 500 or errcode != 0 or "openid" not in payload:
            raise WechatError(502, "WX_UPSTREAM_ERROR", f"unexpected WeChat response errcode={errcode}")

        return WechatCodeExchangeResult(
            openid=payload["openid"],
            unionid=payload.get("unionid"),
            session_key=payload.get("session_key", ""),
        )
