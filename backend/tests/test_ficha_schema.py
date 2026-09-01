"""Testes do dominio da ficha (notas de producao, normalizacao)."""
import pytest
from pydantic import ValidationError

from app.ficha.schema import (
    Acabamento,
    Dimensoes,
    EspecificacaoBucha,
    MedidasBase,
)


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


def test_bruto_medida_acabada_fala_de_medida_final_e_regra_de_producao() -> None:
    notas = " ".join(_spec().notas_producao())

    assert "medida final" in notas
    assert "EM BRUTO" in notas
    assert "regra interna" in notas


def test_bruto_com_sobremetal_avisa_e_nao_cita_regra_de_producao() -> None:
    notas = " ".join(_spec(medidas_base=MedidasBase.COM_SOBREMETAL).notas_producao())

    assert "já incluem sobremetal" in notas
    assert "EM BRUTO" in notas
    assert "regra interna" not in notas


def test_blank_cita_retificado_e_norma() -> None:
    notas = " ".join(_spec(acabamento=Acabamento.BLANK).notas_producao())

    assert "RETIFICADO" in notas
    assert "conforme norma" in notas


def test_blank_forca_medida_base_acabada() -> None:
    spec = _spec(acabamento=Acabamento.BLANK, medidas_base=MedidasBase.COM_SOBREMETAL)

    assert spec.medidas_base is MedidasBase.ACABADA


def test_bucha_macica_gera_nota_de_furo() -> None:
    spec = _spec(dimensoes=Dimensoes(externo=12.0, interno=0.0, comprimento=30.0))

    assert spec.nota_furo() == "Bucha maciça (sem furo)."
    assert _spec().nota_furo() is None


def test_diametro_externo_deve_ser_positivo() -> None:
    with pytest.raises(ValidationError):
        Dimensoes(externo=0.0, interno=0.0, comprimento=10.0)
