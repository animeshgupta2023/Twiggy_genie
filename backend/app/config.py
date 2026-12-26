import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongo_uri: str
    db_name: str = "twiggy_genie"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 72
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    mcp_server_url: str = ""
    cors_origins: str = "*"
    eval_user_ttl_days: int = 2

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def resolved_cors_origins(self) -> list[str]:
        raw = self.cors_origins.strip()
        if not raw or raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]

    @property
    def resolved_mcp_url(self) -> str:
        if self.mcp_server_url:
            return self.mcp_server_url.rstrip("/")
        port = os.getenv("PORT", "8000")
        return f"http://127.0.0.1:{port}/mcp"


settings = Settings()