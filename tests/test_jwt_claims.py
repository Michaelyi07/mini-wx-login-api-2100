"""JWT claim contract: sub/org_id/site_id/auth_status/typ=mini, 2h expiry."""
import jwt as pyjwt

from app.jwt_utils import issue_access_token


def test_claims_and_ttl():
    token, expires_in = issue_access_token(
        "test-secret-only-for-this-unit", "11111111-1111-1111-1111-111111111111",
        "22222222-2222-2222-2222-222222222222", "33333333-3333-3333-3333-333333333333",
        "active", 7200,
    )
    assert expires_in == 7200
    claims = pyjwt.decode(token, "test-secret-only-for-this-unit", algorithms=["HS256"])
    assert claims["sub"] == "11111111-1111-1111-1111-111111111111"
    assert claims["org_id"] == "22222222-2222-2222-2222-222222222222"
    assert claims["site_id"] == "33333333-3333-3333-3333-333333333333"
    assert claims["auth_status"] == "active"
    assert claims["typ"] == "mini"
    assert claims["exp"] - claims["iat"] == 7200


def test_expired_token_rejected():
    token, _ = issue_access_token("k", "s", "o", "site", "active", -10)
    try:
        pyjwt.decode(token, "k", algorithms=["HS256"])
        raise AssertionError("token with negative TTL must not verify")
    except pyjwt.ExpiredSignatureError:
        pass
