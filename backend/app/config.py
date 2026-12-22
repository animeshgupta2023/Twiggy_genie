from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongo_uri: str
    db_name: str = "twiggy_genie"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 72
    gemini_api_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()