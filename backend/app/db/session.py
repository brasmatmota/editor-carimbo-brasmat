"""
Configuracao da engine e sessao do SQLAlchemy.

Este e o unico ponto de contato com o mecanismo de banco de dados.
Trocar de banco no futuro exige apenas alterar `database_url` em
app/core/config.py - nenhum outro modulo deve importar drivers
especificos diretamente. Schema e gerenciado via Alembic
(backend/alembic/), nunca criado/alterado direto pela aplicacao.
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Dependency do FastAPI para injetar uma sessao de banco por requisicao."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
