from functools import lru_cache
import re
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Enterprise Agent Platform"
    app_env: str = "dev"
    database_url: str = "sqlite:///./data/enterprise_agent.db"

    # mock is deterministic and requires no external provider; openai enables real agents.
    agent_mode: Literal["mock", "openai"] = "mock"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    agent_timeout_seconds: float = Field(default=45.0, gt=0, le=300)
    agent_max_retries: int = Field(default=1, ge=0, le=5)
    knowledge_embedding_mode: Literal["keyword", "openai"] = "keyword"
    openai_embedding_model: str = "text-embedding-3-small"
    mcp_tenant_id: str = ""
    mcp_actor_id: str = "mcp-service"
    mcp_allowed_services: str = ""
    worker_poll_seconds: float = Field(default=2.0, gt=0, le=60)
    worker_lease_seconds: int = Field(default=180, ge=30, le=3600)
    worker_max_attempts: int = Field(default=3, ge=1, le=10)
    runtime_max_concurrent_tasks: int = Field(default=8, ge=1, le=500)
    runtime_max_concurrent_tasks_per_tenant: int = Field(default=3, ge=1, le=100)
    runtime_task_timeout_seconds: int = Field(default=300, ge=10, le=7200)
    agent_task_token_budget: int = Field(default=20000, ge=100, le=1000000)
    agent_max_output_tokens: int = Field(default=2048, ge=64, le=16384)
    openai_input_cost_per_1k_usd: float | None = Field(default=None, ge=0)
    openai_output_cost_per_1k_usd: float | None = Field(default=None, ge=0)
    checkpoint_database_url: str | None = None

    log_level: str = "INFO"
    observability_service_name: str = "enterprise-agent-platform"
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str | None = None
    otel_sample_ratio: float = Field(default=1.0, ge=0.0, le=1.0)

    # Untrusted code execution is disabled by default. Production must pin an image digest.
    sandbox_enabled: bool = False
    sandbox_runtime: Literal["docker"] = "docker"
    sandbox_image: str = "python:3.12-slim"
    sandbox_timeout_seconds: int = Field(default=10, ge=1, le=60)
    sandbox_memory_limit: str = "256m"
    sandbox_cpu_limit: str = "1.0"
    sandbox_pids_limit: int = Field(default=64, ge=16, le=256)
    sandbox_output_limit_bytes: int = Field(default=65536, ge=1024, le=1048576)
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    oidc_tenant_claim: str = "tenant_id"
    oidc_roles_claim: str = "roles"
    approval_signing_key: str = "dev-only-insecure-change-me"

    @model_validator(mode="after")
    def validate_runtime_configuration(self):
        if self.app_env == "prod" and (
            self.approval_signing_key == "dev-only-insecure-change-me"
            or len(self.approval_signing_key) < 32
        ):
            raise ValueError("APPROVAL_SIGNING_KEY must be configured with at least 32 characters in prod")
        if self.knowledge_embedding_mode == "openai" and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when KNOWLEDGE_EMBEDDING_MODE=openai")
        if self.agent_mode == "openai" and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when AGENT_MODE=openai")
        if self.sandbox_enabled and not re.fullmatch(r".+@sha256:[0-9a-f]{64}", self.sandbox_image):
            raise ValueError("SANDBOX_IMAGE must be pinned by sha256 digest when sandbox is enabled")
        if not re.fullmatch(r"[1-9][0-9]{0,3}[mg]", self.sandbox_memory_limit):
            raise ValueError("SANDBOX_MEMORY_LIMIT must be a simple value such as 256m or 1g")
        try:
            sandbox_cpu = float(self.sandbox_cpu_limit)
        except (TypeError, ValueError) as exc:
            raise ValueError("SANDBOX_CPU_LIMIT must be numeric") from exc
        if not 0.1 <= sandbox_cpu <= 4.0:
            raise ValueError("SANDBOX_CPU_LIMIT must be between 0.1 and 4.0")
        if self.app_env == "prod" and self.agent_mode == "mock":
            raise ValueError("AGENT_MODE=mock is not allowed in prod")
        if (self.openai_input_cost_per_1k_usd is None) != (self.openai_output_cost_per_1k_usd is None):
            raise ValueError("Configure both OpenAI input and output token prices, or leave both unset")
        return self

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
