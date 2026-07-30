"""Testes de integracao do agrupamento de desenhos carimbados (ZIP e impressao em lote)."""
import io
import zipfile

import fitz
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app

client = TestClient(app)


def _planilha_bytes(linhas: list[tuple[str, str]]) -> bytes:
    """Cada linha: (codigo, data_entrega no formato YYYY-MM-DD)."""
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno", "Cliente", "Entrega"])
    for codigo, entrega in linhas:
        planilha.append([codigo, "Cliente A", entrega])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_bytes() -> bytes:
    documento = fitz.open()
    documento.new_page(width=800, height=600)
    dados = documento.tobytes()
    documento.close()
    return dados


def _criar_e_gravar_desenhos(linhas: list[tuple[str, str]]) -> list[int]:
    """Cria, casa e grava o carimbo de varios desenhos de uma vez. Retorna os ids."""
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(linhas), "application/octet-stream")},
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", (f"{codigo}.pdf", _pdf_bytes(), "application/pdf")) for codigo, _ in linhas],
    )
    desenhos = client.post("/api/v1/desenhos/processar").json()

    ids = []
    for desenho in desenhos:
        client.put(
            f"/api/v1/desenhos/{desenho['id']}/layout",
            json={"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.3, "altura": 0.15},
        )
        client.post(f"/api/v1/desenhos/{desenho['id']}/gravar")
        ids.append(desenho["id"])
    return ids


def test_zip_sem_filtro_inclui_todos_os_carimbados() -> None:
    # 31/07 - 7 dias = 24/07 (mes impar, 2a quinzena) -> ROSA
    # 05/08 - 7 dias = 29/07 (mes impar, 2a quinzena) -> ROSA
    _criar_e_gravar_desenhos([("COD1", "2026-07-31"), ("COD2", "2026-08-05")])

    resposta = client.get("/api/v1/desenhos/zip")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resposta.content)) as zip_arquivo:
        assert sorted(zip_arquivo.namelist()) == ["COD1.pdf", "COD2.pdf"]


def test_zip_filtra_por_cor() -> None:
    # 31/07 - 7 = 24/07 (impar, 2a quinzena) -> ROSA
    # 10/08 - 7 = 03/08 (impar, 1a quinzena) -> AZUL
    _criar_e_gravar_desenhos([("ROSA1", "2026-07-31"), ("AZUL1", "2026-08-10")])

    resposta = client.get("/api/v1/desenhos/zip", params={"cor": "ROSA"})

    assert resposta.status_code == 200
    with zipfile.ZipFile(io.BytesIO(resposta.content)) as zip_arquivo:
        assert zip_arquivo.namelist() == ["ROSA1.pdf"]


def test_zip_404_quando_nada_bate_com_o_filtro() -> None:
    _criar_e_gravar_desenhos([("COD1", "2026-07-31")])  # ROSA

    resposta = client.get("/api/v1/desenhos/zip", params={"cor": "AMARELO"})

    assert resposta.status_code == 404


def test_imprimir_mescla_todos_os_desenhos_do_grupo_num_pdf_so() -> None:
    ids = _criar_e_gravar_desenhos([("COD1", "2026-07-31"), ("COD2", "2026-08-05")])

    resposta = client.get("/api/v1/desenhos/imprimir")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "application/pdf"
    documento = fitz.open(stream=resposta.content, filetype="pdf")
    assert documento.page_count == len(ids)
    assert "COD1" in documento[0].get_text()
    documento.close()
