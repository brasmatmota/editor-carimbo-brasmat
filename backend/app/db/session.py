"""
Configuracao da engine e sessao do SQLAlchemy.

Este e o unico ponto de contato com o mecanismo de banco de dados.
Trocar SQLite por PostgreSQL no futuro exige apenas alterar
`database_url` em app/core/config.py - nenhum outro modulo deve
importar sqlite3 ou drivers especificos diretamente.
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# connect_args e especifico do SQLite (permite uso em threads do FastAPI).
# Quando migrar para PostgreSQL, este parametro deve ser removido.
_connect_args = (
    {"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {}
)

engine = create_engine(settings.database_url, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Dependency do FastAPI para injetar uma sessao de banco por requisicao."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
