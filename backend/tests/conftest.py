"""Fixtures compartilhadas entre os testes de integracao da API."""
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.endpoints.desenhos as desenhos_module
import app.api.v1.endpoints.uploads as uploads_module
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture(autouse=True)
def ambiente_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isola cada teste em uploads/ e banco proprios, sem tocar no estado real."""
    settings = Settings(uploads_dir=tmp_path, generated_dir=tmp_path)
    monkeypatch.setattr(uploads_module, "get_settings", lambda: settings)
    monkeypatch.setattr(desenhos_module, "get_settings", lambda: settings)

    # StaticPool: mantem uma unica conexao viva para o engine inteiro - sem
    # isso, cada sessao pegaria uma conexao nova e, para SQLite em memoria,
    # isso significa um banco vazio (tabelas somem entre conexoes).
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _get_db_override():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db_override
    yield
    app.dependency_overrides.clear()
