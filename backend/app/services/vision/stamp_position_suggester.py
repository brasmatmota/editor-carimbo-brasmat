"""
Sugestao automatica da melhor posicao para o carimbo, via visao computacional.

Principio do projeto: esta IA NUNCA escreve no PDF. Ela apenas retorna
uma regiao sugerida (retangulo, relativo a pagina). A decisao final e
sempre do usuario, que pode aceitar, mover, redimensionar ou ignorar a
sugestao - ela so preenche o ponto de partida da caixa editavel.

Abordagem deliberadamente simples: nao tenta reconhecer "isso e uma
cota" vs "isso e uma tabela" (fragil, sujeito a falso-negativo em
desenhos variados) - so classifica cada pixel como "tem tinta" ou "esta
em branco" e busca o maior retangulo 100% livre de tinta na pagina.
"algoritmo do maior retangulo numa matriz binaria" (classico, via
histograma por linha) - determinístico, sem IA generativa, conforme
definido no briefing do projeto.
"""
from dataclasses import dataclass

import cv2
import fitz
import numpy as np

# Lado maior da imagem usada pra analise, em pixels - resolucao baixa o
# suficiente pro algoritmo rodar instantaneo, alta o suficiente pra nao
# perder linhas finas relevantes.
_RESOLUCAO_ANALISE = 500
# 0-255 (grayscale, 255 = branco puro) - abaixo disso conta como "tem
# marca no papel". Nao e 255 exato pra tolerar leve ruido de
# anti-aliasing/compressao sem acender falso-positivo de "tem tinta".
_LIMIAR_TINTA = 245
# Dilata a mascara de tinta esse tanto (em pixels da imagem de analise)
# antes de buscar a area livre - cria uma folga de seguranca pra caixa
# sugerida nao nascer colada bem em cima de uma linha/texto.
_MARGEM_TINTA_PX = 4
# Regiao menor que isso (fracao da pagina) nao serve pra um carimbo
# legivel - abaixo disso, sugerir_posicao devolve None e quem chama cai
# pra uma posicao padrao em vez de uma caixa inutilmente pequena.
_LARGURA_MINIMA_RELATIVA = 0.12
_ALTURA_MINIMA_RELATIVA = 0.06


@dataclass
class RegiaoSugerida:
    """Retangulo sugerido para o carimbo, relativo a pagina (0.0-1.0) -
    mesma convencao usada pelo Layout que o usuario salva manualmente."""

    x: float
    y: float
    largura: float
    altura: float


def sugerir_posicao(conteudo_pdf: bytes, numero_pagina: int = 1) -> RegiaoSugerida | None:
    """Analisa a pagina do PDF e retorna a maior regiao completamente
    livre de tinta - ou None se a pagina inteira estiver ocupada ou a
    maior regiao livre for pequena demais pra um carimbo legivel, caso
    em que quem chama deve cair para uma posicao padrao.

    `numero_pagina` e 1-indexado, igual toda a convencao ja usada pra
    Layout/marcacoes no resto do projeto.
    """
    mascara_livre = _rasterizar_e_classificar(conteudo_pdf, numero_pagina)
    altura_img, largura_img = mascara_livre.shape

    # Busca a maior AREA ja exigindo uma largura minima utilizavel (nao
    # so filtra depois) - senao a maior area livre da pagina as vezes e
    # um corredor fino e alto (entre linhas de cota, por exemplo), que
    # nao serve pra um carimbo mesmo sobrando bastante espaco ao lado.
    largura_minima_px = round(_LARGURA_MINIMA_RELATIVA * largura_img)
    retangulo_px = _maior_retangulo_livre(mascara_livre, largura_minima_px)
    if retangulo_px is None:
        return None

    x0, y0, largura_px, altura_px = retangulo_px
    regiao = RegiaoSugerida(
        x=x0 / largura_img,
        y=y0 / altura_img,
        largura=largura_px / largura_img,
        altura=altura_px / altura_img,
    )
    if regiao.altura < _ALTURA_MINIMA_RELATIVA:
        return None
    return regiao


def _rasterizar_e_classificar(conteudo_pdf: bytes, numero_pagina: int) -> np.ndarray:
    """Renderiza a pagina em baixa resolucao e devolve uma mascara 0/1
    (uint8) onde 1 = pixel livre de tinta."""
    documento = fitz.open(stream=conteudo_pdf, filetype="pdf")
    try:
        pagina = documento[numero_pagina - 1]
        escala = _RESOLUCAO_ANALISE / max(pagina.rect.width, pagina.rect.height)
        pixmap = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), colorspace=fitz.csGRAY)
        imagem = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width)
    finally:
        documento.close()

    _, tinta = cv2.threshold(imagem, _LIMIAR_TINTA, 255, cv2.THRESH_BINARY_INV)
    if _MARGEM_TINTA_PX > 0:
        kernel = np.ones((_MARGEM_TINTA_PX * 2 + 1, _MARGEM_TINTA_PX * 2 + 1), np.uint8)
        tinta = cv2.dilate(tinta, kernel)

    return (tinta == 0).astype(np.uint8)


def _maior_retangulo_livre(
    livre: np.ndarray, largura_minima_px: int
) -> tuple[int, int, int, int] | None:
    """Maior retangulo totalmente livre numa mascara binaria (1 = livre)
    que tenha pelo menos `largura_minima_px` de largura, via "maior
    retangulo em histograma" aplicado linha a linha - O(altura x
    largura), bem rapido nas resolucoes usadas aqui. Retorna
    (x0, y0, largura, altura) em pixels da mascara, ou None se nenhum
    retangulo livre atingir a largura minima.
    """
    altura_img, largura_img = livre.shape
    alturas = np.zeros(largura_img, dtype=np.int32)
    melhor_area = 0
    melhor_retangulo: tuple[int, int, int, int] | None = None

    for y in range(altura_img):
        alturas = np.where(livre[y] > 0, alturas + 1, 0)
        x0, largura, area, altura = _maior_retangulo_no_histograma(alturas, largura_minima_px)
        if area > melhor_area:
            melhor_area = area
            melhor_retangulo = (x0, y - altura + 1, largura, altura)

    return melhor_retangulo


def _maior_retangulo_no_histograma(
    alturas: np.ndarray, largura_minima_px: int
) -> tuple[int, int, int, int]:
    """Maior retangulo num histograma de barras que tenha pelo menos
    `largura_minima_px` de largura (pilha monotonica, O(n)). Retorna
    (x0, largura, area, altura) do melhor retangulo encontrado - area
    fica 0 se nenhum candidato atingir a largura minima.
    """
    pilha: list[int] = []
    melhor = (0, 0, 0, 0)
    n = len(alturas)

    for i in range(n + 1):
        h_atual = alturas[i] if i < n else 0
        while pilha and alturas[pilha[-1]] >= h_atual:
            topo = pilha.pop()
            altura = alturas[topo]
            esquerda = pilha[-1] + 1 if pilha else 0
            largura = i - esquerda
            area = altura * largura
            if largura >= largura_minima_px and area > melhor[2]:
                melhor = (esquerda, largura, area, altura)
        pilha.append(i)

    return melhor
