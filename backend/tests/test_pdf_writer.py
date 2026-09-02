"""Testes da gravacao do carimbo no PDF (PyMuPDF)."""
import fitz
import pytest

from app.services.pdf.pdf_writer import (
    RecorteDesenho,
    aplicar_recortes,
    girar_paginas,
    gravar_carimbo,
)
from app.stamp.schema import template_padrao

_LARGURA_PADRAO = 800
_ALTURA_PADRAO = 600


def _pdf_simples_bytes(largura: float = _LARGURA_PADRAO, altura: float = _ALTURA_PADRAO) -> bytes:
    documento = fitz.open()
    documento.new_page(width=largura, height=altura)
    dados = documento.tobytes()
    documento.close()
    return dados


def _pdf_com_quadrado_preto(retangulo_relativo: dict[str, float]) -> bytes:
    """PDF de pagina unica com um quadrado solido preto na area dada
    (coordenadas relativas 0.0-1.0, mesma convencao de Layout/Recorte) -
    usado como "conteudo reconhecivel" pra confirmar que aplicar_recortes
    realmente copiou/apagou a area certa."""
    documento = fitz.open()
    pagina = documento.new_page(width=_LARGURA_PADRAO, height=_ALTURA_PADRAO)
    pagina.draw_rect(
        fitz.Rect(
            retangulo_relativo["x"] * _LARGURA_PADRAO,
            retangulo_relativo["y"] * _ALTURA_PADRAO,
            (retangulo_relativo["x"] + retangulo_relativo["largura"]) * _LARGURA_PADRAO,
            (retangulo_relativo["y"] + retangulo_relativo["altura"]) * _ALTURA_PADRAO,
        ),
        color=(0, 0, 0),
        fill=(0, 0, 0),
    )
    dados = documento.tobytes()
    documento.close()
    return dados


def _e_escuro(conteudo_pdf: bytes, x_relativo: float, y_relativo: float) -> bool:
    """Amostra um pixel (bem no centro da area de interesse, pra nao
    pegar borda/anti-aliasing) e diz se e escuro (~preto) ou nao."""
    documento = fitz.open(stream=conteudo_pdf, filetype="pdf")
    try:
        pagina = documento[0]
        x, y = x_relativo * pagina.rect.width, y_relativo * pagina.rect.height
        pixmap = pagina.get_pixmap(clip=fitz.Rect(x - 1, y - 1, x + 1, y + 1))
        r, g, b = pixmap.pixel(pixmap.width // 2, pixmap.height // 2)[:3]
        return (r + g + b) / 3 < 100
    finally:
        documento.close()


@pytest.fixture
def posicao_padrao() -> dict[str, float]:
    return {"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.35, "altura": 0.2}


def _recorte(apagar_origem: bool) -> RecorteDesenho:
    return RecorteDesenho(
        pagina=1,
        origem_x=0.1,
        origem_y=0.1,
        origem_largura=0.2,
        origem_altura=0.2,
        destino_x=0.6,
        destino_y=0.6,
        apagar_origem=apagar_origem,
    )


def test_aplicar_recortes_sem_recortes_devolve_bytes_intactos() -> None:
    entrada = _pdf_simples_bytes()

    assert aplicar_recortes(entrada, []) == entrada


def test_copiar_leva_o_conteudo_pro_destino_e_mantem_a_origem() -> None:
    recorte = _recorte(apagar_origem=False)
    entrada = _pdf_com_quadrado_preto(
        {"x": recorte["origem_x"], "y": recorte["origem_y"], "largura": recorte["origem_largura"], "altura": recorte["origem_altura"]}
    )

    saida = aplicar_recortes(entrada, [recorte])

    assert _e_escuro(saida, 0.2, 0.2)  # centro da origem - ainda preto
    assert _e_escuro(saida, 0.7, 0.7)  # centro do destino - agora tambem preto


def test_recortar_apaga_a_origem_depois_de_colar_no_destino() -> None:
    recorte = _recorte(apagar_origem=True)
    entrada = _pdf_com_quadrado_preto(
        {"x": recorte["origem_x"], "y": recorte["origem_y"], "largura": recorte["origem_largura"], "altura": recorte["origem_altura"]}
    )

    saida = aplicar_recortes(entrada, [recorte])

    assert not _e_escuro(saida, 0.2, 0.2)  # origem virou branco
    assert _e_escuro(saida, 0.7, 0.7)  # destino recebeu a copia


def test_girar_paginas_zero_devolve_bytes_intactos() -> None:
    entrada = _pdf_simples_bytes()

    assert girar_paginas(entrada, 0) == entrada
    assert girar_paginas(entrada, 360) == entrada


def test_girar_paginas_90_troca_orientacao_e_soma_ao_rotate_existente() -> None:
    entrada = _pdf_simples_bytes(largura=800, altura=600)  # paisagem

    saida = girar_paginas(entrada, 90)

    documento = fitz.open(stream=saida, filetype="pdf")
    try:
        pagina = documento[0]
        assert pagina.rotation == 90
        # page.rect ja reflete a rotacao: agora e retrato
        assert pagina.rect.width < pagina.rect.height
    finally:
        documento.close()

    # 90 + 270 = 360 = volta ao normal
    assert fitz.open(stream=girar_paginas(saida, 270), filetype="pdf")[0].rotation == 0


def test_carimbo_sobre_pagina_girada_aparece_no_texto(posicao_padrao: dict) -> None:
    """Depois de girar_paginas, gravar_carimbo continua funcionando (o
    codigo ja lida com page.rotation != 0 via derotation_matrix)."""
    entrada = girar_paginas(_pdf_simples_bytes(), 90)

    saida = gravar_carimbo(entrada, template_padrao(), {"codigo": "FE0G36455"}, posicao_padrao)

    documento = fitz.open(stream=saida, filetype="pdf")
    texto = documento[0].get_text()
    documento.close()
    assert "FE0G36455" in texto


def test_grava_carimbo_retorna_pdf_novo_sem_alterar_bytes_de_entrada(posicao_padrao: dict) -> None:
    entrada = _pdf_simples_bytes()

    valores = {"codigo": "FE0G36455", "cliente": "Cliente A"}
    saida = gravar_carimbo(entrada, template_padrao(), valores, posicao_padrao)

    assert isinstance(saida, bytes)
    assert len(saida) > 0
    assert len(entrada) > 0  # bytes originais nao foram mutados


def test_texto_dos_campos_aparece_no_pdf_gerado(posicao_padrao: dict) -> None:
    entrada = _pdf_simples_bytes()

    valores = {
        "codigo": "FE0G36455",
        "cliente": "Cliente A",
        "pedido": "PED001",
    }
    saida = gravar_carimbo(entrada, template_padrao(), valores, posicao_padrao)

    documento = fitz.open(stream=saida, filetype="pdf")
    texto = documento[0].get_text()
    documento.close()

    assert "FE0G36455" in texto
    assert "Cliente A" in texto
    assert "PED001" in texto


def test_campo_sem_valor_mostra_apenas_o_rotulo(posicao_padrao: dict) -> None:
    entrada = _pdf_simples_bytes()

    saida = gravar_carimbo(entrada, template_padrao(), {"codigo": "FE0G36455"}, posicao_padrao)

    documento = fitz.open(stream=saida, filetype="pdf")
    texto = documento[0].get_text()
    documento.close()

    assert "OS" in texto
    assert "OS:" not in texto  # sem valor, nao deve ter o ":"


def test_linha_baixa_demais_para_a_fonte_ainda_desenha_o_texto() -> None:
    """Regressao: insert_textbox do PyMuPDF nao desenha nada (falha
    silenciosa) quando a fonte calculada nao cabe na altura da linha -
    isso aconteceu de verdade no layout de 6 linhas empilhadas, onde
    cada campo e uma fatia bem baixa do carimbo.
    """
    entrada = _pdf_simples_bytes()

    # Caixa deliberadamente baixa: 6 linhas espremidas em poucos pontos
    # de altura, para forcar o caso em que a fonte "ideal" nao cabe.
    posicao_apertada = {"pagina": 1, "x": 0.1, "y": 0.1, "largura": 0.8, "altura": 0.12}
    saida = gravar_carimbo(entrada, template_padrao(), {"codigo": "FE0G36455"}, posicao_apertada)

    documento = fitz.open(stream=saida, filetype="pdf")
    texto = documento[0].get_text()
    documento.close()

    assert "FE0G36455" in texto
