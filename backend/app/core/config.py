import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    cors_origins: str = "http://localhost:3000"
    frontend_url: str = "http://localhost:3000"
    max_repo_files: int = 1500
    max_file_bytes: int = 500_000
    max_repo_bytes: int = 50_000_000
    clone_timeout_seconds: int = 90

    # Database: set DATABASE_URL (e.g. Neon PostgreSQL) for cloud persistence, else SQLite fallback
    database_url: str | None = None
    database_path: str = "codegraph.db"

    # GitHub OAuth & Session Signing
    github_client_id: str | None = None
    github_client_secret: str | None = None
    github_oauth_redirect_uri: str = "http://localhost:8000/api/v1/auth/github/callback"
    auth_secret: str = secrets.token_urlsafe(32)
    session_ttl_hours: int = 168  # 7 days

    github_token: str | None = None
    groq_api_key: str | None = None
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_timeout_seconds: int = 30
    verify_dns_ssrf: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def github_oauth_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret)

    @property
    def using_postgres(self) -> bool:
        return bool(self.database_url and self.database_url.strip().startswith(("postgres://", "postgresql://")))

    @property
    def resolved_llm_api_key(self) -> str | None:
        return self.groq_api_key or self.llm_api_key


settings = Settings()
