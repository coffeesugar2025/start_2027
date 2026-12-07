from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Enterprise HR Agent Platform"
    app_env: str = "development"
    app_secret_key: str = "development-only-change-me"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"
    database_url: str = "sqlite:///./hr_agent.db"
    redis_url: str = "redis://localhost:6379/0"
    llm_provider: str = "mock"
    openai_api_key: str = ""
    openai_model: str = ""
    log_level: str = "INFO"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

settings = Settings()
