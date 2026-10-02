from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    DATABASE_URL: str = Field(default="postgresql://swarm:swarm@localhost:5432/swarm_db")
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    POD_NAME: str = Field(default="local-dev", alias="HOSTNAME")
    APP_NAME: str = Field(default="target-service")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
