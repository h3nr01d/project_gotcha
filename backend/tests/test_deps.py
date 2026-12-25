"""Tests for app/deps.py: token verification, roles, rate limits (PRO-28).

Requirements: FR-041 (token verification), FR-042 (roles), NFR-001
(authenticated API), NFR-011 (rate limits). Decisions: DEC-008, DEC-009.
Keys are generated per test run; no network or database is used.
"""

from __future__ import annotations

import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded
from starlette.requests import Request as StarletteRequest

from app import deps, main
from app.config import get_settings

SETTINGS = get_settings()
ISSUER = SETTINGS.jwt_issuer
SECRET = "s" * 48  # test-only HS256 key

RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
EC_KEY = ec.generate_private_key(ec.SECP256R1())


def _jwk(public_key, alg: str, kid: str) -> jwt.PyJWK:
    algo = jwt.algorithms.RSAAlgorithm if alg == "RS256" else jwt.algorithms.ECAlgorithm
    data = json.loads(algo.to_jwk(public_key))
    data.update({"kid": kid, "alg": alg, "use": "sig"})
    return jwt.PyJWK(data)


class FakeJWKSClient:
    """Stands in for PyJWKClient: resolves a token's kid against fixed public keys."""

    def __init__(self):
        self.keys = {
            "rsa-1": _jwk(RSA_KEY.public_key(), "RS256", "rsa-1"),
            "ec-1": _jwk(EC_KEY.public_key(), "ES256", "ec-1"),
        }

    def get_signing_key_from_jwt(self, token: str) -> jwt.PyJWK:
        kid = jwt.get_unverified_header(token).get("kid")
        if kid not in self.keys:
            raise jwt.PyJWKClientError(f"Unable to find a signing key that matches: {kid!r}")
        return self.keys[kid]


def make_token(sub="user-1", alg="RS256", key=None, kid="rsa-1", exp_in=300, drop=(), **overrides) -> str:
    now = int(time.time())
    claims = {
        "sub": sub,
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + exp_in,
        "role": "authenticated",
    }
    claims.update(overrides)
    for name in drop:
        claims.pop(name, None)
    if key is None:
        key = {"RS256": RSA_KEY, "ES256": EC_KEY, "HS256": SECRET}[alg]
    headers = {"kid": kid} if kid else {}
    return jwt.encode(claims, key, algorithm=alg, headers=headers)


ROLES_BY_USER = {
    "user-1": frozenset({"auditor"}),
    "approver-1": frozenset({"approver"}),
    "admin-1": frozenset({"admin"}),
    "nobody": frozenset(),
}


def build_app() -> FastAPI:
    app = FastAPI()
    app.state.limiter = deps.limiter
    app.add_exception_handler(HTTPException, main.http_exception_handler)
    app.add_exception_handler(RateLimitExceeded, main.rate_limit_handler)

    @app.get("/whoami")
    def whoami(user: deps.CurrentUser = Depends(deps.current_user)):
        return {"id": user.id, "roles": sorted(user.roles)}

    @app.get("/approve")
    def approve(user: deps.CurrentUser = Depends(deps.require_role("approver", "admin"))):
        return {"ok": True}

    @app.post("/upload")
    @deps.limiter.limit(deps.UPLOAD_LIMIT)
    def upload(request: Request, user: deps.CurrentUser = Depends(deps.current_user)):
        return {"ok": True}

    @app.post("/payout")
    @deps.limiter.limit(deps.PAYOUT_LIMIT)
    def payout(request: Request, user: deps.CurrentUser = Depends(deps.require_role("approver", "admin"))):
        return {"ok": True}

    return app


# Built once: slowapi registers a limit per decorated route, so rebuilding the
# app per test would stack duplicate limits on the same endpoint.
APP = build_app()


@pytest.fixture
def loader_calls():
    return []


@pytest.fixture
def client(monkeypatch, loader_calls):
    monkeypatch.setattr(deps, "get_jwks_client", lambda: FakeJWKSClient())
    monkeypatch.setattr(SETTINGS, "supabase_jwt_secret", None)

    def loader(user_id):
        loader_calls.append(user_id)
        return ROLES_BY_USER.get(user_id, frozenset())

    cache = deps.RoleCache(loader)
    APP.dependency_overrides[deps.get_role_cache] = lambda: cache
    deps.limiter.reset()
    yield TestClient(APP)
    APP.dependency_overrides.clear()
    deps.limiter.reset()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---- 401: missing or invalid tokens (FR-041, NFR-001) -----------------------


def test_no_token_is_401_with_bearer_challenge(client):
    r = client.get("/whoami")
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["Bearer", "Bearer not-a-jwt", "Basic dXNlcjpwYXNz"])
def test_malformed_authorization_is_401(client, header):
    assert client.get("/whoami", headers={"Authorization": header}).status_code == 401


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(make_token(exp_in=-10), id="expired"),
        pytest.param(make_token(aud="anon"), id="wrong-audience"),
        pytest.param(make_token(iss="https://other-project.supabase.co/auth/v1"), id="wrong-issuer"),
        pytest.param(make_token(drop=("sub",)), id="missing-sub"),
        pytest.param(make_token(drop=("exp",)), id="missing-exp"),
        pytest.param(make_token(kid="unknown-kid"), id="unknown-kid"),
        pytest.param(make_token(key=OTHER_RSA_KEY), id="signed-by-other-key"),
        pytest.param(make_token(kid=None), id="no-kid"),
    ],
)
def test_invalid_asymmetric_tokens_are_401(client, token):
    r = client.get("/whoami", headers=auth(token))
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid or missing access token"


def test_alg_none_is_401(client):
    token = jwt.encode(
        {"sub": "user-1", "aud": "authenticated", "iss": ISSUER, "exp": 9999999999}, None, algorithm="none"
    )
    assert client.get("/whoami", headers=auth(token)).status_code == 401


def test_error_body_never_echoes_token_or_claims(client):
    token = make_token(sub="secret-user-id", exp_in=-10)
    r = client.get("/whoami", headers=auth(token))
    assert token not in r.text and "secret-user-id" not in r.text


# ---- valid tokens --------------------------------------------------------------


def test_valid_rs256_token_via_jwks(client):
    r = client.get("/whoami", headers=auth(make_token()))
    assert r.status_code == 200
    assert r.json() == {"id": "user-1", "roles": ["auditor"]}


def test_valid_es256_token_via_jwks(client):
    r = client.get("/whoami", headers=auth(make_token(alg="ES256", kid="ec-1")))
    assert r.status_code == 200


# ---- HS256 fallback (DEC-008) ---------------------------------------------------


def test_hs256_rejected_when_no_secret_configured(client):
    assert client.get("/whoami", headers=auth(make_token(alg="HS256", kid=None))).status_code == 401


def test_hs256_accepted_with_configured_secret(client, monkeypatch):
    monkeypatch.setattr(SETTINGS, "supabase_jwt_secret", SECRET)
    assert client.get("/whoami", headers=auth(make_token(alg="HS256", kid=None))).status_code == 200


def test_hs256_with_wrong_secret_is_401(client, monkeypatch):
    monkeypatch.setattr(SETTINGS, "supabase_jwt_secret", SECRET)
    token = make_token(alg="HS256", kid=None, key="t" * 48)
    assert client.get("/whoami", headers=auth(token)).status_code == 401


def test_hs256_signed_with_public_key_cannot_confuse_verifier(client, monkeypatch):
    """Algorithm confusion: an HS256 token keyed with the RSA public key must not verify."""
    monkeypatch.setattr(SETTINGS, "supabase_jwt_secret", SECRET)
    public_pem = RSA_KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = {"alg": "HS256", "typ": "JWT", "kid": "rsa-1"}
    claims = {"sub": "user-1", "aud": "authenticated", "iss": ISSUER, "exp": int(time.time()) + 300}
    signing_input = (
        jwt.utils.base64url_encode(json.dumps(header).encode())
        + b"."
        + jwt.utils.base64url_encode(json.dumps(claims).encode())
    )
    import hashlib
    import hmac

    sig = jwt.utils.base64url_encode(hmac.new(public_pem, signing_input, hashlib.sha256).digest())
    token = (signing_input + b"." + sig).decode()
    assert client.get("/whoami", headers=auth(token)).status_code == 401


# ---- roles (FR-042, DEC-009) -----------------------------------------------------


@pytest.mark.parametrize("sub", ["user-1", "nobody"])
def test_wrong_role_is_403(client, sub):
    r = client.get("/approve", headers=auth(make_token(sub=sub)))
    assert r.status_code == 403
    assert r.json()["detail"] == "Insufficient role"


@pytest.mark.parametrize("sub", ["approver-1", "admin-1"])
def test_allowed_role_passes(client, sub):
    assert client.get("/approve", headers=auth(make_token(sub=sub))).status_code == 200


def test_invalid_token_on_role_endpoint_is_401_not_403(client):
    assert client.get("/approve", headers=auth(make_token(sub="approver-1", exp_in=-5))).status_code == 401


@pytest.mark.parametrize("roles", [(), ("reviewer",), ("approver", "superuser")])
def test_require_role_rejects_unknown_roles(roles):
    with pytest.raises(ValueError):
        deps.require_role(*roles)


def test_roles_are_cached_for_the_ttl(client, loader_calls):
    for _ in range(3):
        client.get("/whoami", headers=auth(make_token()))
    assert loader_calls == ["user-1"]


def test_role_cache_expires_so_revocation_takes_effect():
    now = [1000.0]
    roles = {"u": frozenset({"approver"})}
    cache = deps.RoleCache(lambda uid: roles[uid], ttl=60, clock=lambda: now[0])
    assert cache.get("u") == {"approver"}
    roles["u"] = frozenset()  # revoked
    now[0] += 59
    assert cache.get("u") == {"approver"}  # still cached
    now[0] += 2
    assert cache.get("u") == frozenset()  # revocation visible after 60 s


def test_role_lookup_failure_fails_closed_with_503(monkeypatch):
    monkeypatch.setattr(deps, "get_jwks_client", lambda: FakeJWKSClient())

    def broken(_user_id):
        raise ConnectionError("db down")

    APP.dependency_overrides[deps.get_role_cache] = lambda: deps.RoleCache(broken)
    try:
        r = TestClient(APP).get("/whoami", headers=auth(make_token()))
    finally:
        APP.dependency_overrides.clear()
    assert r.status_code == 503
    assert "db down" not in r.text


def test_load_roles_from_db_ignores_unknown_roles(monkeypatch):
    class Query:
        def __init__(self):
            self.filters = []

        def select(self, *_):
            return self

        def eq(self, column, value):
            self.filters.append((column, value))
            return self

        def execute(self):
            assert self.filters == [("user_id", "u-9")]
            return type("R", (), {"data": [{"role": "approver"}, {"role": "root"}, {"role": "auditor"}]})()

    class Supabase:
        def table(self, name):
            assert name == "user_roles"
            return Query()

    from app.db import client as db_client

    monkeypatch.setattr(db_client, "get_supabase", lambda: Supabase())
    assert deps.load_roles_from_db("u-9") == frozenset({"approver", "auditor"})


# ---- rate limits (NFR-011) ---------------------------------------------------------


def test_sixth_upload_in_a_minute_is_429(client):
    headers = auth(make_token())
    codes = [client.post("/upload", headers=headers).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]
    r = client.post("/upload", headers=headers)
    body = r.json()
    assert body["error_id"]  # every error carries one (NFR-017)
    assert {k: body[k] for k in ("detail", "status_code")} == {
        "detail": "Too many requests, try again shortly",
        "status_code": 429,
    }
    assert r.headers["Retry-After"] == "60"


def test_upload_limit_is_per_user(client):
    for _ in range(5):
        client.post("/upload", headers=auth(make_token(sub="user-1")))
    assert client.post("/upload", headers=auth(make_token(sub="user-1"))).status_code == 429
    assert client.post("/upload", headers=auth(make_token(sub="approver-1"))).status_code == 200


def test_fourth_payout_call_in_a_minute_is_429(client):
    headers = auth(make_token(sub="approver-1"))
    codes = [client.post("/payout", headers=headers).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_rate_limit_key_uses_user_then_ip():
    scope = {"type": "http", "headers": [], "client": ("203.0.113.7", 1234), "method": "GET", "path": "/"}
    request = StarletteRequest(scope)
    assert deps.rate_limit_key(request) == "ip:203.0.113.7"
    request.state.user_id = "user-1"
    assert deps.rate_limit_key(request) == "user:user-1"


def test_main_app_registers_limiter_and_429_handler():
    assert main.app.state.limiter is deps.limiter
    assert RateLimitExceeded in main.app.exception_handlers
