from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "Ahmedabad Prepaid API"
    database_url: str = "sqlite:///./prepaid.db"
    jwt_secret: str = "development-only-change-this-secret-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    redis_url: str = "redis://localhost:6379/0"
    cache_enabled: bool = True
    rate_limit: str = "120/minute"
    seed_on_start: bool = True
    environment: str = "development"

settings = Settings()
