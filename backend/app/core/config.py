"""
Configuracoes centrais da aplicacao.

Todas as configuracoes sensiveis ou que variam por ambiente (dev, staging,
producao) devem ser lidas daqui, nunca hardcoded nos servicos. Isso mantem
o codigo de negocio desacoplado de detalhes de infraestrutura.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracoes da aplicacao, carregadas de variaveis de ambiente ou .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Editor Inteligente de Carimbos"
    api_v1_prefix: str = "/api/v1"

    # Banco de dados. SQLite hoje, PostgreSQL no futuro apenas trocando a URL,
    # pois toda a camada de acesso a dados usa SQLAlchemy (ver app/db).
    database_url: str = "sqlite:///./editor_carimbo.db"

    # Diretorios de armazenamento de arquivos.
    uploads_dir: Path = Path("../uploads")
    generated_dir: Path = Path("../generated")

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Retorna a instancia singleton de Settings (cacheada por processo)."""
    return Settings()
