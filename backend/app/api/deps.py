"""API dependencies: DB session and authenticated current user."""

import os
from functools import lru_cache

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError
from sqlalchemy.orm import Session

from ..database import get_db

_ALLOWED_DEMO_ROLES = {"pharmacist", "district_officer", "admin"}
_ALLOWED_JWT_ALGORITHMS = {"ES256", "RS256"}


@lru_cache(maxsize=4)
def _jwks_client(supabase_url: str) -> PyJWKClient:
    return PyJWKClient(
        f"{supabase_url}/auth/v1/.well-known/jwks.json",
        cache_jwk_set=True,
        lifespan=300,
        timeout=5,
    )


def _auth_error(detail: str = "Invalid or expired access token") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def _identity(user_id: object, app_metadata: object) -> dict[str, str]:
    if not isinstance(user_id, str) or not user_id or len(user_id) > 120:
        raise _auth_error()
    metadata = app_metadata if isinstance(app_metadata, dict) else {}
    role = metadata.get("role", "pharmacist")
    if not isinstance(role, str) or role not in _ALLOWED_DEMO_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid account role")
    return {"id": user_id, "role": role}


def _verify_shared_secret_token(token: str, supabase_url: str) -> dict[str, str]:
    publishable_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not publishable_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SUPABASE_PUBLISHABLE_KEY is required for this signing-key configuration",
        )
    try:
        response = httpx.get(
            f"{supabase_url}/auth/v1/user",
            headers={"apikey": publishable_key, "Authorization": f"Bearer {token}"},
            timeout=5,
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase Auth could not be reached",
        ) from exc
    if response.status_code in {401, 403}:
        raise _auth_error()
    if response.status_code >= 500:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Auth is unavailable"
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase Auth returned an unexpected response",
        )
    try:
        user = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase Auth returned invalid data",
        ) from exc
    if not isinstance(user, dict):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase Auth returned invalid data",
        )
    return _identity(user.get("id"), user.get("app_metadata"))


def _verify_supabase_token(token: str) -> dict[str, str]:
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not supabase_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is not configured",
        )
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise _auth_error() from exc
    algorithm = header.get("alg")
    if algorithm == "HS256":
        return _verify_shared_secret_token(token, supabase_url)
    if algorithm not in _ALLOWED_JWT_ALGORITHMS:
        raise _auth_error()
    try:
        signing_key = _jwks_client(supabase_url).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=[algorithm],
            audience="authenticated",
            issuer=f"{supabase_url}/auth/v1",
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase signing keys are unavailable",
        ) from exc
    except (jwt.PyJWTError, PyJWKClientError) as exc:
        raise _auth_error() from exc
    return _identity(claims.get("sub"), claims.get("app_metadata"))


def get_current_user(request: Request) -> dict[str, str]:
    """Verify Supabase access tokens; accept simulated identities only in local demo mode."""
    authorization = request.headers.get("Authorization", "").strip()
    if authorization:
        scheme, separator, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not separator or not token.strip():
            raise _auth_error("A valid Bearer access token is required")
        return _verify_supabase_token(token.strip())

    app_env = os.getenv("APP_ENV", "production").strip().lower()
    demo_enabled = os.getenv("DEMO_AUTH_ENABLED", "").strip().lower() == "true"
    if app_env not in {"development", "demo"} or not demo_enabled or os.getenv("VERCEL"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Demo identity headers are disabled; configure production authentication.",
        )

    user_id = (request.headers.get("X-User-Id") or "").strip()
    user_role = (request.headers.get("X-User-Role") or "").strip()
    if not user_id or not user_role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User identity is required"
        )
    if len(user_id) > 120 or user_role not in _ALLOWED_DEMO_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invalid demo identity or role"
        )
    return {"id": user_id, "role": user_role}


def get_db_session(db: Session = Depends(get_db)) -> Session:
    """Expose the request-scoped database session to route handlers."""
    return db


def get_current_user_dep(request: Request) -> dict[str, str]:
    """Resolve the verified identity for authenticated route handlers."""
    return get_current_user(request)
