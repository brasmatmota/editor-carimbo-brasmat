"""Testes da gravacao do carimbo no PDF (PyMuPDF)."""
from pathlib import Path

import fitz
import pytest

from app.services.pdf.pdf_writer import gravar_carimbo
from app.stamp.schema import template_padrao


def _criar_pdf_simples(caminho: Path, largura: float = 800, altura: float = 600) -> None:
    documento = fitz.open()
    documento.new_page(width=largura, height=altura)
    documento.save(caminho)
    documento.close()


@pytest.fixture
def posicao_padrao() -> dict[str, float]:
    return {"pagina": 1, "x": 0.6, "y": 0.05, "largura": 0.35, "altura": 0.2}


def test_grava_carimbo_e_gera_arquivo_novo(tmp_path: Path, posicao_padrao: dict) -> None:
    entrada = tmp_path / "original.pdf"
    saida = tmp_path / "generated" / "original.pdf"
    _criar_pdf_simples(entrada)

    valores = {"codigo": "FE0G36455", "cliente": "Cliente A"}
    gravar_carimbo(entrada, saida, template_padrao(), valores, posicao_padrao)

    assert saida.is_file()
    assert entrada.stat().st_size > 0  # original nao foi apagado/truncado


def test_texto_dos_campos_aparece_no_pdf_gerado(tmp_path: Path, posicao_padrao: dict) -> None:
    entrada = tmp_path / "original.pdf"
    saida = tmp_path / "gerado.pdf"
    _criar_pdf_simples(entrada)

    valores = {
        "codigo": "FE0G36455",
        "cliente": "Cliente A",
        "pedido": "PED001",
    }
    gravar_carimbo(entrada, saida, template_padrao(), valores, posicao_padrao)

    documento = fitz.open(saida)
    texto = documento[0].get_text()
    documento.close()

    assert "FE0G36455" in texto
    assert "Cliente A" in texto
    assert "PED001" in texto


def test_campo_sem_valor_mostra_apenas_o_rotulo(tmp_path: Path, posicao_padrao: dict) -> None:
    entrada = tmp_path / "original.pdf"
    saida = tmp_path / "gerado.pdf"
    _criar_pdf_simples(entrada)

    gravar_carimbo(entrada, saida, template_padrao(), {"codigo": "FE0G36455"}, posicao_padrao)

    documento = fitz.open(saida)
    texto = documento[0].get_text()
    documento.close()

    assert "OS" in texto
    assert "OS:" not in texto  # sem valor, nao deve ter o ":"


def test_linha_baixa_demais_para_a_fonte_ainda_desenha_o_texto(tmp_path: Path) -> None:
    """Regressao: insert_textbox do PyMuPDF nao desenha nada (falha
    silenciosa) quando a fonte calculada nao cabe na altura da linha -
    isso aconteceu de verdade no layout de 6 linhas empilhadas, onde
    cada campo e uma fatia bem baixa do carimbo.
    """
    entrada = tmp_path / "original.pdf"
    saida = tmp_path / "gerado.pdf"
    _criar_pdf_simples(entrada)

    # Caixa deliberadamente baixa: 6 linhas espremidas em poucos pontos
    # de altura, para forcar o caso em que a fonte "ideal" nao cabe.
    posicao_apertada = {"pagina": 1, "x": 0.1, "y": 0.1, "largura": 0.8, "altura": 0.12}
    gravar_carimbo(
        entrada, saida, template_padrao(), {"codigo": "FE0G36455"}, posicao_apertada
    )

    documento = fitz.open(saida)
    texto = documento[0].get_text()
    documento.close()

    assert "FE0G36455" in texto
