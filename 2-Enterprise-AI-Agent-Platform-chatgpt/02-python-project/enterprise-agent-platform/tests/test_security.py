from types import SimpleNamespace
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials

from app.core import security


def _request():
    return Request({"type": "http", "method": "GET", "path": "/", "headers": []})


def test_production_jwt_signature_issuer_audience_and_claim_mapping(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    settings = SimpleNamespace(
        app_env="prod", oidc_issuer="https://issuer.example/",
        oidc_audience="agent-api", oidc_jwks_url="https://issuer.example/jwks",
        oidc_tenant_claim="tenant_id", oidc_roles_claim="roles",
    )
    class FakeJwks:
        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key=private_key.public_key())
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "_jwks_client", lambda url: FakeJwks())
    token = jwt.encode({
        "sub": "operator-7", "tenant_id": "tenant-blue", "roles": ["incident:read"],
        "iss": settings.oidc_issuer, "aud": settings.oidc_audience,
        "iat": int(time.time()), "exp": int(time.time()) + 3600,
    }, private_key, algorithm="RS256")
    principal = security.get_current_principal(
        _request(), HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    )
    assert principal.subject == "operator-7"
    assert principal.tenant_id == "tenant-blue"
    assert principal.roles == frozenset({"incident:read"})


def test_production_jwt_rejects_wrong_audience(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    settings = SimpleNamespace(
        app_env="prod", oidc_issuer="https://issuer.example/",
        oidc_audience="agent-api", oidc_jwks_url="https://issuer.example/jwks",
        oidc_tenant_claim="tenant_id", oidc_roles_claim="roles",
    )
    class FakeJwks:
        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key=private_key.public_key())
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "_jwks_client", lambda url: FakeJwks())
    token = jwt.encode({
        "sub": "operator-7", "tenant_id": "tenant-blue", "roles": [],
        "iss": settings.oidc_issuer, "aud": "wrong-api",
        "iat": int(time.time()), "exp": int(time.time()) + 3600,
    }, private_key, algorithm="RS256")
    with pytest.raises(HTTPException) as exc:
        security.get_current_principal(
            _request(), HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        )
    assert exc.value.status_code == 401


def test_approval_signature_binds_tenant_run_and_requester():
    from app.services.incident_service import action_digest
    args = {"service_name": "orders", "recommended_action": "inspect pool"}
    base = action_digest("review_and_execute_remediation", args,
                         tenant_id="tenant-a", run_id="run-1", requester_id="alice")
    assert base != action_digest("review_and_execute_remediation", args,
                                 tenant_id="tenant-b", run_id="run-1", requester_id="alice")
    assert base != action_digest("review_and_execute_remediation", args,
                                 tenant_id="tenant-a", run_id="run-2", requester_id="alice")
    assert base != action_digest("review_and_execute_remediation", args,
                                 tenant_id="tenant-a", run_id="run-1", requester_id="bob")


def test_production_settings_require_external_approval_signing_secret():
    from pydantic import ValidationError
    from app.core.config import Settings
    with pytest.raises(ValidationError):
        Settings(app_env="prod")
    configured = Settings(app_env="prod", approval_signing_key="s" * 48, agent_mode="openai", openai_api_key="sk-test")
    assert len(configured.approval_signing_key) >= 32
