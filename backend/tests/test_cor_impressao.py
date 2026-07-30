"""Testes da regra de cor de impressao (quadro fisico do PCP)."""
from datetime import date

import pytest

from app.services.producao.cor_impressao import CorImpressao, calcular_cor_impressao

# Espelha o quadro fisico exatamente: (mes, dia, cor esperada).
_CASOS_DO_QUADRO = [
    (1, 1, CorImpressao.AZUL), (1, 15, CorImpressao.AZUL), (1, 16, CorImpressao.ROSA), (1, 31, CorImpressao.ROSA),
    (2, 1, CorImpressao.VERDE), (2, 15, CorImpressao.VERDE), (2, 16, CorImpressao.AMARELO), (2, 28, CorImpressao.AMARELO),
    (3, 1, CorImpressao.AZUL), (3, 15, CorImpressao.AZUL), (3, 16, CorImpressao.ROSA), (3, 31, CorImpressao.ROSA),
    (4, 1, CorImpressao.VERDE), (4, 15, CorImpressao.VERDE), (4, 16, CorImpressao.AMARELO), (4, 30, CorImpressao.AMARELO),
    (5, 1, CorImpressao.AZUL), (5, 15, CorImpressao.AZUL), (5, 16, CorImpressao.ROSA), (5, 31, CorImpressao.ROSA),
    (6, 1, CorImpressao.VERDE), (6, 15, CorImpressao.VERDE), (6, 16, CorImpressao.AMARELO), (6, 30, CorImpressao.AMARELO),
    (7, 1, CorImpressao.AZUL), (7, 15, CorImpressao.AZUL), (7, 16, CorImpressao.ROSA), (7, 31, CorImpressao.ROSA),
    (8, 1, CorImpressao.VERDE), (8, 15, CorImpressao.VERDE), (8, 16, CorImpressao.AMARELO), (8, 31, CorImpressao.AMARELO),
    (9, 1, CorImpressao.AZUL), (9, 15, CorImpressao.AZUL), (9, 16, CorImpressao.ROSA), (9, 30, CorImpressao.ROSA),
    (10, 1, CorImpressao.VERDE), (10, 15, CorImpressao.VERDE), (10, 16, CorImpressao.AMARELO), (10, 31, CorImpressao.AMARELO),
    (11, 1, CorImpressao.AZUL), (11, 15, CorImpressao.AZUL), (11, 16, CorImpressao.ROSA), (11, 30, CorImpressao.ROSA),
    (12, 1, CorImpressao.VERDE), (12, 15, CorImpressao.VERDE), (12, 16, CorImpressao.AMARELO), (12, 31, CorImpressao.AMARELO),
]


@pytest.mark.parametrize("mes,dia,cor_esperada", _CASOS_DO_QUADRO)
def test_bate_com_o_quadro_fisico_do_pcp(mes: int, dia: int, cor_esperada: CorImpressao) -> None:
    assert calcular_cor_impressao(date(2026, mes, dia)) == cor_esperada
