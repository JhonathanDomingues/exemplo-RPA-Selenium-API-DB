"""Configuração da API, lida de variáveis de ambiente (12-factor)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(
        default="sqlite:///./coletor.db",
        description="URL SQLAlchemy. Postgres em produção; SQLite aceito para dev e testes.",
    )
    api_key: str = Field(default="dev-key", description="Chave exigida no header X-API-Key para escrita.")
    cors_origins: str = Field(default="*", description="Origens permitidas, separadas por vírgula.")
    log_sql: bool = False

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sqlalchemy_url(self) -> str:
        """Normaliza URLs `postgres://`/`postgresql://` para o driver psycopg 3."""
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
