"""Request dependencies: token verification, roles and rate limits (PRO-28).

- Tokens: Supabase access tokens are verified against the project's JWKS
  (asymmetric keys). Legacy projects on the shared HS256 secret fall back to
  SUPABASE_JWT_SECRET (DEC-008). The algorithm list is fixed per key type, so a
  token cannot pick its own verification method.
- Roles: read from public.user_roles per request, cached for ~60 s so a
  revocation takes effect within a minute (DEC-009, FR-042).
- Rate limits: slowapi, keyed by user id (NFR-011). In-memory, so per instance.

Error responses never echo the token or any claim value.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, Dict, FrozenSet, Optional, Tuple

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

logger = logging.getLogger("gotcha.auth")

ROLES = ("auditor", "approver", "admin")  # must match the user_roles check constraint
AUDIENCE = "authenticated"
ASYMMETRIC_ALGORITHMS = ("RS256", "ES256")
ROLE_CACHE_SECONDS = 60.0

# Per-user limits (NFR-011). Endpoints apply them with @limiter.limit(...).
UPLOAD_LIMIT = "5/minute"
PAYOUT_LIMIT = "3/minute"

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    roles: FrozenSet[str]

    def has_any(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))


def _unauthorized(reason: str) -> HTTPException:
    # The reason goes to the log only; the client always sees the same message.
    logger.info("Rejected token: %s", reason)
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


# ---------------------------------------------------------------------------
# Token verification
# ---------------------------------------------------------------------------


@lru_cache
def get_jwks_client() -> jwt.PyJWKClient:
    """Cached JWKS client. PyJWKClient caches keys and refetches on an unknown kid (rotation)."""
    return jwt.PyJWKClient(get_settings().jwks_url, cache_keys=True, lifespan=600)


def verify_token(token: str) -> Dict:
    """Return the verified claims, or raise a 401 HTTPException."""
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise _unauthorized("malformed header") from None

    alg = header.get("alg")
    if alg in ASYMMETRIC_ALGORITHMS:
        try:
            key = get_jwks_client().get_signing_key_from_jwt(token).key
        except jwt.PyJWTError as exc:
            raise _unauthorized(f"no signing key ({type(exc).__name__})") from None
    elif alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise _unauthorized("HS256 token but no SUPABASE_JWT_SECRET configured")
        key = settings.supabase_jwt_secret
    else:
        raise _unauthorized(f"unsupported alg {alg!r}")

    try:
        return jwt.decode(
            token,
            key,
            algorithms=[alg],
            audience=AUDIENCE,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise _unauthorized(type(exc).__name__) from None


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

RoleLoader = Callable[[str], FrozenSet[str]]


def load_roles_from_db(user_id: str) -> FrozenSet[str]:
    from app.db.client import get_supabase

    rows = get_supabase().table("user_roles").select("role").eq("user_id", user_id).execute().data or []
    return frozenset(r["role"] for r in rows if r.get("role") in ROLES)


class RoleCache:
    """Small thread-safe TTL cache in front of a role loader."""

    def __init__(self, loader: RoleLoader, ttl: float = ROLE_CACHE_SECONDS, clock=time.monotonic) -> None:
        self._loader = loader
        self._ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: Dict[str, Tuple[float, FrozenSet[str]]] = {}

    def get(self, user_id: str) -> FrozenSet[str]:
        now = self._clock()
        with self._lock:
            hit = self._entries.get(user_id)
            if hit and now - hit[0] < self._ttl:
                return hit[1]
        roles = self._loader(user_id)
        with self._lock:
            self._entries[user_id] = (now, roles)
        return roles

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_role_cache = RoleCache(load_roles_from_db)


def get_role_cache() -> RoleCache:
    """Dependency hook, so tests can swap in a fake loader."""
    return _role_cache


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------


def current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    role_cache: RoleCache = Depends(get_role_cache),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _unauthorized("no bearer token")
    claims = verify_token(credentials.credentials)
    user_id = str(claims["sub"])
    try:
        roles = role_cache.get(user_id)
    except Exception as exc:  # noqa: BLE001 - fail closed when roles cannot be read
        logger.warning("Role lookup failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Role lookup unavailable") from None
    request.state.user_id = user_id  # rate-limit key
    return CurrentUser(id=user_id, roles=roles)


def require_role(*allowed: str) -> Callable[..., CurrentUser]:
    """Dependency factory: 403 unless the user holds at least one of `allowed`.

    There is no implied hierarchy: list every role that may call the endpoint,
    e.g. require_role("approver", "admin").
    """
    unknown = set(allowed) - set(ROLES)
    if not allowed or unknown:
        raise ValueError(f"require_role needs roles from {ROLES}; got {sorted(unknown) or 'none'}")

    def dependency(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if not user.has_any(*allowed):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return user

    return dependency


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------


def rate_limit_key(request: Request) -> str:
    """Per user once current_user has run; per client address otherwise."""
    user_id = getattr(request.state, "user_id", None)
    return f"user:{user_id}" if user_id else f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=rate_limit_key)
