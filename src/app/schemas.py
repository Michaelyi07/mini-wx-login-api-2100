"""Response schemas. The login response model is closed (extra=forbid):
session_key and openid are structurally unable to appear in any response body.
"""
from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    code: str = Field(min_length=1)


class ErrorResponse(BaseModel):
    code: str
    message: str


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str
    expires_in: int
    auth_status: str
    enterprise_role: str
