"""Testes de integracao dos endpoints de upload."""
import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app

client = TestClient(app)


def _planilha_bytes() -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Cliente"])
    planilha.append(["FE0G36455", "Cliente A"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_upload_excel_retorna_registros() -> None:
    arquivos = {
        "arquivo": (
            "planilha.xlsx",
            _planilha_bytes(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }

    response = client.post("/api/v1/uploads/excel", files=arquivos)

    assert response.status_code == 200
    corpo = response.json()
    assert len(corpo) == 1
    assert corpo[0]["codigo_interno"] == "FE0G36455"


def test_upload_excel_rejeita_extensao_errada() -> None:
    arquivos = {"arquivo": ("desenho.pdf", b"%PDF-1.4", "application/pdf")}

    response = client.post("/api/v1/uploads/excel", files=arquivos)

    assert response.status_code == 400


def test_upload_drawings_salva_varios_pdfs() -> None:
    arquivos = [
        ("arquivos", ("FE0G36455.pdf", b"%PDF-1.4", "application/pdf")),
        ("arquivos", ("FE0G36456.pdf", b"%PDF-1.4", "application/pdf")),
    ]

    response = client.post("/api/v1/uploads/drawings", files=arquivos)

    assert response.status_code == 200
    assert response.json() == ["FE0G36455.pdf", "FE0G36456.pdf"]


def test_upload_drawings_rejeita_arquivo_nao_pdf() -> None:
    arquivos = [("arquivos", ("planilha.xlsx", _planilha_bytes(), "application/octet-stream"))]

    response = client.post("/api/v1/uploads/drawings", files=arquivos)

    assert response.status_code == 400
