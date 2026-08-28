"""Testes de integracao do recurso Recorte (copiar/recortar uma area do desenho)."""
import io

import fitz
from openpyxl import Workbook

from tests._auth import cliente_autenticado

client = cliente_autenticado()

_LARGURA_PADRAO = 800
_ALTURA_PADRAO = 600


def _planilha_bytes(codigo: str) -> bytes:
    workbook = Workbook()
    planilha = workbook.active
    planilha.append(["Codigo Interno"])
    planilha.append([codigo])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_com_quadrado_preto_bytes(x: float, y: float, largura: float, altura: float) -> bytes:
    """PDF de pagina unica com um quadrado solido preto na area dada
    (coordenadas relativas 0.0-1.0) - conteudo reconhecivel o bastante
    pra confirmar, no PDF ja gravado, que o recorte realmente copiou a
    area certa pro lugar certo."""
    documento = fitz.open()
    pagina = documento.new_page(width=_LARGURA_PADRAO, height=_ALTURA_PADRAO)
    pagina.draw_rect(
        fitz.Rect(
            x * _LARGURA_PADRAO,
            y * _ALTURA_PADRAO,
            (x + largura) * _LARGURA_PADRAO,
            (y + altura) * _ALTURA_PADRAO,
        ),
        color=(0, 0, 0),
        fill=(0, 0, 0),
    )
    dados = documento.tobytes()
    documento.close()
    return dados


def _e_escuro(conteudo_pdf: bytes, x_relativo: float, y_relativo: float) -> bool:
    documento = fitz.open(stream=conteudo_pdf, filetype="pdf")
    try:
        pagina = documento[0]
        x, y = x_relativo * pagina.rect.width, y_relativo * pagina.rect.height
        pixmap = pagina.get_pixmap(clip=fitz.Rect(x - 1, y - 1, x + 1, y + 1))
        r, g, b = pixmap.pixel(pixmap.width // 2, pixmap.height // 2)[:3]
        return (r + g + b) / 3 < 100
    finally:
        documento.close()


def _criar_desenho(codigo: str = "FE0G36455", conteudo_pdf: bytes | None = None) -> int:
    client.post(
        "/api/v1/uploads/excel",
        files={"arquivo": ("p.xlsx", _planilha_bytes(codigo), "application/octet-stream")},
    )
    client.post(
        "/api/v1/uploads/drawings",
        files=[("arquivos", (f"{codigo}.pdf", conteudo_pdf or _pdf_com_quadrado_preto_bytes(0, 0, 0, 0), "application/pdf"))],
    )
    resultado = client.post("/api/v1/desenhos/processar").json()
    return next(item["id"] for item in resultado if item["codigo_interno"] == codigo)


_CORPO_RECORTE = {
    "pagina": 1,
    "origem_x": 0.1,
    "origem_y": 0.1,
    "origem_largura": 0.2,
    "origem_altura": 0.2,
    "destino_x": 0.6,
    "destino_y": 0.6,
    "apagar_origem": False,
}


def test_criar_e_listar_recorte() -> None:
    desenho_id = _criar_desenho()

    resposta_criar = client.post(f"/api/v1/desenhos/{desenho_id}/recortes", json=_CORPO_RECORTE)
    assert resposta_criar.status_code == 200
    assert resposta_criar.json()["destino_x"] == 0.6

    resposta_listar = client.get(f"/api/v1/desenhos/{desenho_id}/recortes")
    assert len(resposta_listar.json()) == 1


def test_editar_recorte_reposiciona_o_destino() -> None:
    desenho_id = _criar_desenho()
    recorte_id = client.post(f"/api/v1/desenhos/{desenho_id}/recortes", json=_CORPO_RECORTE).json()["id"]

    corpo_editado = {**_CORPO_RECORTE, "destino_x": 0.3, "destino_y": 0.3}
    resposta = client.put(f"/api/v1/desenhos/{desenho_id}/recortes/{recorte_id}", json=corpo_editado)

    assert resposta.status_code == 200
    assert resposta.json()["destino_x"] == 0.3


def test_apagar_recorte() -> None:
    desenho_id = _criar_desenho()
    recorte_id = client.post(f"/api/v1/desenhos/{desenho_id}/recortes", json=_CORPO_RECORTE).json()["id"]

    resposta = client.delete(f"/api/v1/desenhos/{desenho_id}/recortes/{recorte_id}")

    assert resposta.status_code == 204
    assert client.get(f"/api/v1/desenhos/{desenho_id}/recortes").json() == []


def test_criar_recorte_para_desenho_inexistente_retorna_404() -> None:
    resposta = client.post("/api/v1/desenhos/999/recortes", json=_CORPO_RECORTE)

    assert resposta.status_code == 404


def test_gravar_carimbo_aplica_o_recorte_copiando_sem_apagar_origem() -> None:
    desenho_id = _criar_desenho(
        conteudo_pdf=_pdf_com_quadrado_preto_bytes(0.1, 0.1, 0.2, 0.2)
    )
    client.post(
        f"/api/v1/desenhos/{desenho_id}/recortes",
        json={**_CORPO_RECORTE, "apagar_origem": False},
    )
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.0, "y": 0.8, "largura": 0.15, "altura": 0.1},
    )

    resposta = client.post(f"/api/v1/desenhos/{desenho_id}/gravar")
    assert resposta.status_code == 200

    pdf_gerado = client.get(f"/api/v1/desenhos/{desenho_id}/pdf-gerado").content
    assert _e_escuro(pdf_gerado, 0.2, 0.2)  # origem intacta
    assert _e_escuro(pdf_gerado, 0.7, 0.7)  # copiado no destino


def test_gravar_carimbo_com_recortar_apaga_a_origem() -> None:
    desenho_id = _criar_desenho(
        conteudo_pdf=_pdf_com_quadrado_preto_bytes(0.1, 0.1, 0.2, 0.2)
    )
    client.post(
        f"/api/v1/desenhos/{desenho_id}/recortes",
        json={**_CORPO_RECORTE, "apagar_origem": True},
    )
    client.put(
        f"/api/v1/desenhos/{desenho_id}/layout",
        json={"pagina": 1, "x": 0.0, "y": 0.8, "largura": 0.15, "altura": 0.1},
    )

    client.post(f"/api/v1/desenhos/{desenho_id}/gravar")

    pdf_gerado = client.get(f"/api/v1/desenhos/{desenho_id}/pdf-gerado").content
    assert not _e_escuro(pdf_gerado, 0.2, 0.2)  # origem apagada
    assert _e_escuro(pdf_gerado, 0.7, 0.7)  # destino recebeu a copia
