"""Testes de integracao do processamento/listagem de desenhos."""
import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.endpoints.desenhos as desenhos_module
import app.api.v1.endpoints.uploads as uploads_module
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _ambiente_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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


def _planilha_bytes(codigos: list[str]) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Cliente"])
    for codigo in codigos:
        planilha.append([codigo, "Cliente A"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_processar_persiste_e_indica_pdf_nao_encontrado() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={
            "arquivo": (
                "planilha.xlsx",
                _planilha_bytes(["FE0G36455", "FE0G36456"]),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", ("FE0G36455.pdf", b"%PDF-1.4", "application/pdf"))],
    )

    response = client.post("/api/v1/desenhos/processar")

    assert response.status_code == 200
    corpo = {item["codigo_interno"]: item for item in response.json()}
    assert corpo["FE0G36455"]["encontrado"] is True
    assert corpo["FE0G36455"]["nome_arquivo_pdf"] == "FE0G36455.pdf"
    assert corpo["FE0G36456"]["encontrado"] is False
    assert corpo["FE0G36456"]["nome_arquivo_pdf"] is None


def test_reprocessar_substitui_resultado_anterior() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p1.xlsx", _planilha_bytes(["A1"]), "application/octet-stream")},
    )
    client.post("/api/v1/desenhos/processar")

    time.sleep(0.05)  # garante mtime distinto do arquivo anterior
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p2.xlsx", _planilha_bytes(["B2"]), "application/octet-stream")},
    )
    client.post("/api/v1/desenhos/processar")

    resposta = client.get("/api/v1/desenhos")
    codigos = [item["codigo_interno"] for item in resposta.json()]
    assert codigos == ["B2"]


def test_processar_sem_excel_retorna_erro_claro() -> None:
    response = client.post("/api/v1/desenhos/processar")

    assert response.status_code == 400


def test_obter_pdf_retorna_bytes_do_arquivo() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(["FE0G36455"]), "application/octet-stream")},
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", ("FE0G36455.pdf", b"%PDF-1.4 conteudo", "application/pdf"))],
    )
    desenho = client.post("/api/v1/desenhos/processar").json()[0]

    resposta = client.get(f"/api/v1/desenhos/{desenho['id']}/pdf")

    assert resposta.status_code == 200
    assert resposta.content == b"%PDF-1.4 conteudo"
    assert resposta.headers["content-type"] == "application/pdf"


def test_obter_pdf_404_quando_desenho_nao_encontrado() -> None:
    response = client.get("/api/v1/desenhos/999/pdf")

    assert response.status_code == 404


def test_obter_pdf_404_quando_desenho_sem_pdf_associado() -> None:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(["SEM-PDF"]), "application/octet-stream")},
    )
    desenho = client.post("/api/v1/desenhos/processar").json()[0]

    response = client.get(f"/api/v1/desenhos/{desenho['id']}/pdf")

    assert response.status_code == 404
