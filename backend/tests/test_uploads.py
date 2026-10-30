"""Testes de integracao dos endpoints de upload."""
import io

from openpyxl import Workbook

from tests._auth import cliente_autenticado

client = cliente_autenticado()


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


def _tif_1x1_bytes() -> bytes:
    """TIF minimo (1 pixel cinza, sem compressao) montado a mao - o
    projeto nao depende de Pillow so pra gerar uma imagem de teste."""
    import struct

    entradas = [  # (tag, tipo SHORT=3/LONG=4, valor)
        (256, 3, 1), (257, 3, 1), (258, 3, 8), (259, 3, 1),
        (262, 3, 1), (273, 4, 8 + 2 + 8 * 12 + 4), (278, 3, 1), (279, 4, 1),
    ]
    ifd = struct.pack("<H", len(entradas))
    ifd += b"".join(struct.pack("<HHII", tag, tipo, 1, valor) for tag, tipo, valor in entradas)
    ifd += struct.pack("<I", 0)
    return b"II*\x00" + struct.pack("<I", 8) + ifd + b"\x80"


def test_upload_drawings_converte_tif_para_pdf() -> None:
    response = client.post(
        "/api/v1/uploads/drawings", files=[("arquivos", ("154347.tif", _tif_1x1_bytes(), "image/tiff"))]
    )

    assert response.status_code == 200
    assert response.json() == ["154347.pdf"]
