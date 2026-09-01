"""Testes do gerador da ficha em PDF."""
import fitz

from app.ficha.schema import Acabamento, Dimensoes, EspecificacaoBucha, MedidasBase
from app.services.ficha.ficha_generator import gerar_ficha

_CODIGO = "BUCHA-TESTE-001"


def _spec(**overrides) -> EspecificacaoBucha:
    base = dict(
        descricao_cliente="BUCHA DE METAL DURO G50 - EXT:20,0 X INT:05,0 X COMP:51,0 - Normal",
        grade="G50",
        acabamento=Acabamento.BRUTO,
        medidas_base=MedidasBase.ACABADA,
        dimensoes=Dimensoes(externo=20.0, interno=5.0, comprimento=51.0),
    )
    base.update(overrides)
    return EspecificacaoBucha(**base)


def _texto_da_ficha(spec: EspecificacaoBucha) -> str:
    dados, _ = gerar_ficha(spec, _CODIGO)
    documento = fitz.open(stream=dados, filetype="pdf")
    try:
        assert documento.page_count == 1
        return documento[0].get_text()
    finally:
        documento.close()


def test_ficha_e_um_pdf_a4_paisagem_de_uma_pagina() -> None:
    dados, zona = gerar_ficha(_spec(), _CODIGO)

    documento = fitz.open(stream=dados, filetype="pdf")
    try:
        pagina = documento[0]
        assert pagina.rect.width > pagina.rect.height  # paisagem
        assert round(pagina.rect.width) == 842
    finally:
        documento.close()

    assert 0.0 <= zona.x <= 1.0 and 0.0 <= zona.y <= 1.0
    assert zona.largura > 0 and zona.altura > 0
    assert zona.x + zona.largura <= 1.0
    assert zona.y + zona.altura <= 1.0


def test_ficha_mostra_codigo_grade_cotas_e_avisos() -> None:
    texto = _texto_da_ficha(_spec())

    assert _CODIGO in texto
    assert "G50" in texto
    # cotas exatamente como informadas (medida final do cliente)
    assert "20,0" in texto
    assert "5,0" in texto
    assert "51,0" in texto
    assert "SEM ESCALA" in texto
    assert "ÁREA DO CARIMBO" in texto
    assert "medida final" in texto


def test_ficha_de_blank_troca_o_selo_e_a_nota() -> None:
    texto = _texto_da_ficha(_spec(acabamento=Acabamento.BLANK))

    assert "RETIFICADO" in texto
    assert "conforme norma" in texto


def test_ficha_de_bucha_macica_nao_quebra_e_avisa_sem_furo() -> None:
    texto = _texto_da_ficha(
        _spec(dimensoes=Dimensoes(externo=12.0, interno=0.0, comprimento=30.0))
    )

    assert "sem furo" in texto


def test_bytes_de_entrada_nao_sao_necessarios_e_saida_e_valida() -> None:
    dados, _ = gerar_ficha(_spec(medidas_base=MedidasBase.COM_SOBREMETAL), _CODIGO)

    assert isinstance(dados, bytes) and len(dados) > 500
