"""Fixtures compartilhadas entre os testes de integracao da API."""
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.endpoints.buchas as buchas_module
import app.api.v1.endpoints.desenhos as desenhos_module
import app.api.v1.endpoints.pedidos_cliente as pedidos_cliente_module
import app.api.v1.endpoints.uploads as uploads_module
import app.storage.supabase_storage as storage_module
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from tests._storage_fake import StorageFake


@pytest.fixture(autouse=True)
def ambiente_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isola cada teste em storage/banco proprios, sem tocar no estado real.

    O storage precisa ser trocado por um fake em memoria (nao so um
    `uploads_dir`/`generated_dir` locais, que nem existem mais como campo
    de Settings): desde a migracao pro Supabase Storage, salvar/ler/listar
    sempre passam pelo bucket real (mesmo bucket de producao, sem
    ambiente de teste separado) - sem esse fake, rodar a suite gravaria
    planilhas/PDFs de teste no storage real a cada execucao.
    """
    settings = Settings()
    monkeypatch.setattr(uploads_module, "get_settings", lambda: settings)
    monkeypatch.setattr(desenhos_module, "get_settings", lambda: settings)
    monkeypatch.setattr(buchas_module, "get_settings", lambda: settings)
    monkeypatch.setattr(pedidos_cliente_module, "get_settings", lambda: settings)

    fake = StorageFake()
    for nome_funcao in ("salvar", "ler", "existe", "listar", "mais_recente"):
        monkeypatch.setattr(storage_module, nome_funcao, getattr(fake, nome_funcao))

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
