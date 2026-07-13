"""Testes de integracao da gravacao do carimbo via API."""
import io

import fitz
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app

client = TestClient(app)


def _planilha_bytes(codigo: str) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Cliente"])
    planilha.append([codigo, "Cliente A"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _planilha_completa_bytes(codigo: str) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(
        ["Codigo Interno", "Pedido", "Item", "OS", "Quantidade", "Cliente", "Entrega"]
    )
    planilha.append([codigo, "2607928", "1", "12345", 10, "Cliente A", "2026-07-31"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_bytes() -> bytes:
    documento = fitz.open()
    documento.new_page(width=800, height=600)
    dados = documento.tobytes()
    documento.close()
    return dados


def _criar_desenho(codigo: str = "FE0G36455") -> int:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(codigo), "application/octet-stream")},
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", (f"{codigo}.pdf", _pdf_bytes(), "application/pdf"))],
    )
    resultado = client.post("/api/v1/desenhos/processar").json()
    return resultado[0]["id"]


def test_gravar_sem_layout_retorna_erro_claro() -> None:
    desenho_id = _criar_desenho()

    response = client.post(f"/api/v1/desenhos/{desenho_id}/gravar")

    assert response.status_code == 400


def test_gravar_com_layout_marca_carimbado_e_serve_pdf_gerado() -> None:
    desenho_id = _criar_desenho()
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.3, "altura": 0.15},
    )

    resposta = client.post(f"/api/v1/desenhos/{desenho_id}/gravar")
    assert resposta.status_code == 200
    assert resposta.json()["carimbado"] is True

    pdf_gerado = client.get(f"/api/v1/desenhos/{desenho_id}/pdf-gerado")
    assert pdf_gerado.status_code == 200
    assert pdf_gerado.headers["content-type"] == "application/pdf"

    documento = fitz.open(stream=pdf_gerado.content, filetype="pdf")
    texto = documento[0].get_text()
    documento.close()
    assert "FE0G36455" in texto


def test_pdf_gerado_404_antes_de_gravar() -> None:
    desenho_id = _criar_desenho()

    response = client.get(f"/api/v1/desenhos/{desenho_id}/pdf-gerado")

    assert response.status_code == 404


def test_carimbo_combina_pedido_item_antecipa_entrega_e_formata_quantidade() -> None:
    codigo = "FE0G36455"
    client.post(
        "/api/v1/uploads/excel",
        files={
            "arquivo": ("p.xlsx", _planilha_completa_bytes(codigo), "application/octet-stream")
        },
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", (f"{codigo}.pdf", _pdf_bytes(), "application/pdf"))],
    )
    desenho_id = client.post("/api/v1/desenhos/processar").json()[0]["id"]
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.3, "altura": 0.15},
    )

    client.post(f"/api/v1/desenhos/{desenho_id}/gravar")
    pdf_gerado = client.get(f"/api/v1/desenhos/{desenho_id}/pdf-gerado")

    documento = fitz.open(stream=pdf_gerado.content, filetype="pdf")
    texto = documento[0].get_text()
    documento.close()

    assert "2607928/1" in texto  # pedido + item combinados
    assert "12345" in texto  # OS
    assert "10" in texto and "10.0" not in texto  # quantidade sem ".0"
    assert "24/07/2026" in texto  # entrega (31/07) antecipada em 7 dias, formato BR
    assert "Item" not in texto
    assert "Observações" not in texto
