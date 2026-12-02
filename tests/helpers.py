"""Shared respx helpers. Every response is fabricated test data."""
SUCCESS_PAYLOAD = {
    "openid": "oX-fabricated-openid-0001",
    "unionid": "uX-fabricated-unionid-0001",
    "session_key": "Xf4bS3cr3tK3y==fabricated",
}


def mock_success(route):
    route.respond(json=dict(SUCCESS_PAYLOAD))


def mock_errcode(route, errcode: int):
    route.respond(json={"errcode": errcode, "errmsg": "fabricated error"})
