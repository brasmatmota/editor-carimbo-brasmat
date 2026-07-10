"""Testes de integracao do salvamento da posicao do carimbo (Layout)."""
import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app

client = TestClient(app)


def _planilha_bytes(codigo: str) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno"])
    planilha.append([codigo])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _criar_desenho(codigo: str = "FE0G36455") -> int:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(codigo), "application/octet-stream")},
    )
    resultado = client.post("/api/v1/desenhos/processar").json()
    return resultado[0]["id"]


def test_obter_layout_inexistente_retorna_nulo() -> None:
    desenho_id = _criar_desenho()

    response = client.get(f"/api/v1/desenhos/{desenho_id}/layout")

    assert response.status_code == 200
    assert response.json() is None


def test_salvar_e_reler_layout() -> None:
    desenho_id = _criar_desenho()
    corpo = {"pagina": 1, "x": 0.6, "y": 0.8, "largura": 0.3, "altura": 0.12}

    resposta_salvar = client.put(f"/api/v1/desenhos/{desenho_id}/layout", json=corpo)
    assert resposta_salvar.status_code == 200
    assert resposta_salvar.json()["x"] == 0.6

    resposta_ler = client.get(f"/api/v1/desenhos/{desenho_id}/layout")
    assert resposta_ler.json()["largura"] == 0.3


def test_salvar_layout_de_novo_atualiza_em_vez_de_duplicar() -> None:
    desenho_id = _criar_desenho()
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.1, "y": 0.1, "largura": 0.2, "altura": 0.1},
    )

    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.5, "y": 0.5, "largura": 0.2, "altura": 0.1},
    )

    resposta = client.get(f"/api/v1/desenhos/{desenho_id}/layout")
    assert resposta.json()["x"] == 0.5


def test_salvar_layout_para_desenho_inexistente_retorna_404() -> None:
    response = client.put(
        "/api/v1/desenhos/999/layout",
        json={"pagina": 1, "x": 0.1, "y": 0.1, "largura": 0.2, "altura": 0.1},
    )

    assert response.status_code == 404


def test_reprocessar_preserva_id_e_layout_do_desenho_que_continua() -> None:
    """Regressao: reprocessar (upsert) nao pode orfanizar um layout salvo."""
    desenho_id = _criar_desenho("FE0G36455")
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.6, "y": 0.8, "largura": 0.3, "altura": 0.12},
    )

    # Reprocessa com o mesmo codigo (upload de mais um PDF, por exemplo).
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", ("FE0G36456.pdf", b"%PDF-1.4", "application/pdf"))],
    )
    resultado = client.post("/api/v1/desenhos/processar").json()
    novo_id = next(item["id"] for item in resultado if item["codigo_interno"] == "FE0G36455")

    assert novo_id == desenho_id

    layout = client.get(f"/api/v1/desenhos/{desenho_id}/layout").json()
    assert layout is not None
    assert layout["x"] == 0.6
