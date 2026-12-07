"""Authentication and authorization primitives.

Development identity headers are deliberately unavailable outside dev/test.
Production accepts OIDC JWTs verified against the configured JWKS endpoint.
"""
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from app.core.config import get_settings

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant_id: str
    roles: frozenset[str]


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_jwk_set=True, lifespan=300)


def _unauthorized(message: str = "Authentication required") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=message,
                         headers={"WWW-Authenticate": "Bearer"})


def get_current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    settings = get_settings()
    if settings.app_env in {"dev", "test"}:
        subject = request.headers.get("X-Dev-User")
        tenant = request.headers.get("X-Dev-Tenant")
        roles = request.headers.get("X-Dev-Roles", "incident:read,incident:create,approval:decide")
        if not subject or not tenant:
            raise _unauthorized("Provide X-Dev-User and X-Dev-Tenant in dev/test")
        return Principal(subject, tenant, frozenset(x.strip() for x in roles.split(",") if x.strip()))

    if not credentials or not settings.oidc_issuer or not settings.oidc_audience or not settings.oidc_jwks_url:
        raise _unauthorized()
    try:
        signing_key = _jwks_client(settings.oidc_jwks_url).get_signing_key_from_jwt(credentials.credentials)
        claims: dict[str, Any] = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256", "ES256"],
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer,
            options={"require": ["exp", "iat", "sub"]},
        )
    except Exception as exc:
        raise _unauthorized("Invalid or expired access token") from exc
    tenant = claims.get(settings.oidc_tenant_claim)
    roles_claim = claims.get(settings.oidc_roles_claim, [])
    if isinstance(roles_claim, str):
        roles_claim = [roles_claim]
    if not isinstance(tenant, str) or not tenant or not isinstance(roles_claim, list):
        raise _unauthorized("Required tenant or role claims are missing")
    return Principal(str(claims["sub"]), tenant, frozenset(str(x) for x in roles_claim))


def require_roles(*required: str):
    def dependency(principal: Annotated[Principal, Depends(get_current_principal)]) -> Principal:
        if not (principal.roles.intersection(required) or "platform:admin" in principal.roles):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return principal
    return dependency


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
