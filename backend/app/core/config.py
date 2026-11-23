"""
Configuracoes centrais da aplicacao.

Todas as configuracoes sensiveis ou que variam por ambiente (dev, staging,
producao) devem ser lidas daqui, nunca hardcoded nos servicos. Isso mantem
o codigo de negocio desacoplado de detalhes de infraestrutura.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracoes da aplicacao, carregadas de variaveis de ambiente ou .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Editor Inteligente de Carimbos"
    api_v1_prefix: str = "/api/v1"

    # Banco de dados (PostgreSQL/Supabase). Trocar de banco no futuro e so
    # trocar a URL, pois toda a camada de acesso a dados usa SQLAlchemy
    # (ver app/db) e o schema e gerenciado via Alembic (backend/alembic/).
    database_url: str = ""

    # Armazenamento de arquivos (Supabase Storage) - Render (hospedagem
    # planejada do backend) nao tem disco persistente no plano gratuito,
    # entao uploads/gerados nao podem ficar em disco local.
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_storage_bucket: str = "editor-carimbo"
    # Prefixos (como "pastas") dentro do bucket - mantidos como string,
    # nao mais Path, ja que nao sao mais caminhos de disco local.
    uploads_prefix_excel: str = "uploads/excel"
    uploads_prefix_pdfs: str = "uploads/pdfs"
    # PDFs de pedido de compra de bucha/blank (varios itens por arquivo) -
    # guardados so como referencia/rastreabilidade; a ficha gerada de cada
    # item vai para uploads_prefix_pdfs como qualquer "desenho".
    uploads_prefix_pedidos_bucha: str = "uploads/pedidos-bucha"
    # PDF original do pedido de compra do cliente (conferencia com o relatorio).
    uploads_prefix_pedidos_cliente: str = "uploads/pedidos-cliente"
    generated_prefix: str = "generated"

    cors_origins: list[str] = ["http://localhost:5173"]

    # Login unico compartilhado (sem papeis/permissoes - "todo mundo ve
    # tudo", decisao do Vinicius). Senha nunca em texto puro: gerar o hash
    # com backend/scripts/gerar_hash_senha.py, rodado localmente (a senha
    # em si nunca sai da maquina de quem gera).
    auth_username: str = ""
    auth_password_hash: str = ""
    auth_jwt_secret: str = ""

    # SMTP (hospedagem HostGator) para envio do lote carimbado por e-mail (Etapa 7).
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_default_to: str = ""


@lru_cache
def get_settings() -> Settings:
    """Retorna a instancia singleton de Settings (cacheada por processo)."""
    return Settings()
