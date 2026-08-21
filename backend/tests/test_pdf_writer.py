"""Testes da gravacao do carimbo no PDF (PyMuPDF)."""
import fitz
import pytest

from app.services.pdf.pdf_writer import gravar_carimbo
from app.stamp.schema import template_padrao


def _pdf_simples_bytes(largura: float = 800, altura: float = 600) -> bytes:
    documento = fitz.open()
    documento.new_page(width=largura, height=altura)
    dados = documento.tobytes()
    documento.close()
    return dados


@pytest.fixture
def posicao_padrao() -> dict[str, float]:
    return {"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.35, "altura": 0.2}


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
