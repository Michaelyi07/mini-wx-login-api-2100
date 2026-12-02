"""App factory."""
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .api.mini_auth import router as mini_auth_router
from .logging_setup import configure_logging


def create_app() -> FastAPI:
    configure_logging(os.environ.get("LOG_LEVEL", "INFO"))
    app = FastAPI(
        title="Mini Program Auth API",
        version="1.0.0",
        description="wx.login code exchange and session token issuance (ticket S3-MINI-010)",
    )
    app.include_router(mini_auth_router)

    # keep every error body in the same {code, message} shape as business errors
    @app.exception_handler(RequestValidationError)
    def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"code": "VALIDATION_ERROR", "message": str(exc.errors()[:3])},
        )

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    return app


app = create_app()
