"""
Regra de negocio do PCP (Programacao e Controle de Producao): qual cor
de papel usar para imprimir cada desenho, de acordo com a data de
entrega gravada no carimbo.

Regra (definida pelo quadro fisico do PCP, ver imagem compartilhada
2026-07-27): meses impares usam AZUL (1a quinzena) / ROSA (2a quinzena);
meses pares usam VERDE (1a quinzena) / AMARELO (2a quinzena). A "data de
entrega" usada aqui e sempre a mesma que sai impressa no carimbo (ja
com a antecipacao de seguranca aplicada), nao a data bruta do ERP -
assim a cor do papel bate com a data que a producao le no desenho.
"""
from datetime import date
from enum import Enum


class CorImpressao(str, Enum):
    AZUL = "AZUL"
    ROSA = "ROSA"
    VERDE = "VERDE"
    AMARELO = "AMARELO"


def calcular_cor_impressao(data_entrega_carimbo: date) -> CorImpressao:
    primeira_quinzena = data_entrega_carimbo.day <= 15
    mes_impar = data_entrega_carimbo.month % 2 == 1

    if mes_impar:
        return CorImpressao.AZUL if primeira_quinzena else CorImpressao.ROSA
    return CorImpressao.VERDE if primeira_quinzena else CorImpressao.AMARELO
