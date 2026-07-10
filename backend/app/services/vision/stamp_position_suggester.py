"""
Sugestao automatica da melhor posicao para o carimbo, via visao computacional.

Principio do projeto: esta IA NUNCA escreve no PDF. Ela apenas retorna
uma regiao sugerida (retangulo). A decisao final e sempre do usuario,
que pode aceitar, mover, redimensionar ou cancelar a sugestao.

Abordagem: OpenCV + algoritmos deterministicos (deteccao de contornos,
analise de densidade de pixels/regioes ocupadas), sem IA generativa.
Analisa: moldura do desenho, quadro de legenda, cotas, tabelas e
desenhos, para localizar a maior regiao livre disponivel.

Implementacao completa prevista para a etapa "IA de sugestao de posicao",
que e a ULTIMA etapa do fluxo, conforme definido no briefing do projeto.
"""
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RegiaoSugerida:
    """Retangulo sugerido para o carimbo, em coordenadas do PDF (pontos)."""

    x: float
    y: float
    largura: float
    altura: float
    confianca: float  # 0.0 a 1.0 - o quao "livre" a regiao realmente esta


def sugerir_posicao(caminho_pdf: Path, numero_pagina: int = 0) -> RegiaoSugerida:
    """Analisa a pagina do PDF e retorna a melhor regiao livre para o carimbo.

    TODO (etapa final): implementar pipeline OpenCV:
    1. Rasterizar a pagina em alta resolucao (via pdf_reader).
    2. Detectar regioes ocupadas (contornos, densidade de tinta).
    3. Buscar o maior retangulo livre com heuristica de area maxima.
    """
    raise NotImplementedError("Sera implementado na etapa de IA de sugestao de posicao")
