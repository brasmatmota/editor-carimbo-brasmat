"""
Sugestao automatica da melhor posicao para o carimbo, via visao computacional.

Principio do projeto: esta IA NUNCA escreve no PDF. Ela apenas retorna
uma regiao sugerida (retangulo, relativo a pagina). A decisao final e
sempre do usuario, que pode aceitar, mover, redimensionar ou ignorar a
sugestao - ela so preenche o ponto de partida da caixa editavel.

Abordagem deliberadamente simples: classifica cada pixel como "tem tinta"
ou "esta em branco" e busca o maior retangulo livre - "algoritmo do maior
retangulo numa matriz binaria" (classico, via histograma por linha),
deterministico, sem IA generativa.

Refinamentos pedidos pelo Vinicius (2026-09-03):
- TETO de tamanho = uma "celula de dobra" da folha. A folha e sempre A4 e
  o esquema de dobra faz 3 colunas x 2 linhas -> celula ~ 1/3 x 1/2 da
  pagina. Sem teto, o algoritmo as vezes sugeria uma caixa gigante so pra
  aproveitar o maior vazio da folha.
- Linhas finas (moldura, cotas, chamadas, eixos) sao removidas antes da
  busca - podem ficar por baixo do carimbo (o Vinicius ja faz isso na mao,
  com fundo branco). So texto/informacao nao pode ser coberto.
- Com o teto, varios retangulos empatam na area maxima e o primeiro
  vence -> desempate natural no topo-esquerda (onde o Vinicius quer), sem
  regra explicita de canto.
"""
from dataclasses import dataclass

import cv2
import fitz
import numpy as np

# Lado maior da imagem usada pra analise, em pixels.
_RESOLUCAO_ANALISE = 500
# 0-255 (grayscale, 255 = branco puro) - abaixo disso conta como "tem
# marca no papel".
_LIMIAR_TINTA = 245
# Dilata a mascara de tinta esse tanto (px da imagem de analise) antes de
# buscar - folga pra caixa nao nascer colada em cima de uma linha/texto.
_MARGEM_TINTA_PX = 4

# --- Deteccao de linha (removida antes da busca) ---------------------------
# Um componente conta como "linha" (cobrivel) se for a moldura externa
# (retangulo quase do tamanho da pagina, praticamente oco) OU um traco
# comprido e fino (cota, linha de chamada, eixo).
_LINHA_COMPRIMENTO_MIN_RELATIVO = 0.20  # diagonal do bbox / lado maior da pagina
_LINHA_ESPESSURA_MAX_PX = 2  # menor lado do bbox, na imagem de 500 px (~1 mm)
_MOLDURA_LADO_MIN_RELATIVO = 0.85  # bbox cobre >= 85% da pagina nos dois eixos
_MOLDURA_PREENCHIMENTO_MAX = 0.08  # area / (bbox_w*bbox_h) - retangulo oco

# --- Teto de tamanho (celula de dobra da A4, 3x2) --------------------------
_CELULA_LARGURA_RELATIVA = 1 / 3
_CELULA_ALTURA_RELATIVA = 1 / 2
_INSET_CELULA = 0.9  # usa 90% da celula - folga pra linha de dobra
# Plano B: se nao couber um tamanho legivel numa celula, pode passar dela
# ("entre as dobras"), buscando o maior branco.
_TETO_RELAXADO_LARGURA = 0.55
_TETO_RELAXADO_ALTURA = 0.62
# Abaixo disso o carimbo nao fica legivel impresso na A4 - devolve None e
# quem chama cai pra uma posicao padrao. Largura minima e baixa de
# proposito: numa caixa estreita os 6 campos empilham numa coluna so
# (ver _organizar_em_colunas no pdf_writer) - continua legivel.
_LARGURA_MINIMA_RELATIVA = 0.15
_ALTURA_MINIMA_RELATIVA = 0.09

# O carimbo quase sempre vai no canto superior esquerdo (e o que o Vinicius
# faz na mao). Antes da busca livre, tenta so essa regiao - se tiver um
# espaco >= minimo ali, ganha mesmo que exista um vao um pouco maior em
# outro canto. So cai pra busca no resto da folha se o topo-esquerda
# estiver tomado.
_ANCORA_TOPO_ESQUERDA = (0.0, 0.0, 0.62, 0.66)


@dataclass
class RegiaoSugerida:
    """Retangulo sugerido para o carimbo, relativo a pagina (0.0-1.0) -
    mesma convencao usada pelo Layout que o usuario salva manualmente."""

    x: float
    y: float
    largura: float
    altura: float


def sugerir_posicao(conteudo_pdf: bytes, numero_pagina: int = 1) -> RegiaoSugerida | None:
    """Analisa a pagina e retorna a maior regiao livre que cabe numa
    celula de dobra da folha - ou None se nao houver espaco pra um carimbo
    legivel, caso em que quem chama cai para uma posicao padrao.

    `numero_pagina` e 1-indexado, igual toda a convencao do projeto.
    """
    mascara_livre = _rasterizar_e_classificar(conteudo_pdf, numero_pagina)
    altura_img, largura_img = mascara_livre.shape

    largura_minima_px = round(_LARGURA_MINIMA_RELATIVA * largura_img)
    altura_minima_px = round(_ALTURA_MINIMA_RELATIVA * altura_img)

    # Primeiro tenta caber numa celula; se nao der em nenhum canto, relaxa
    # o teto. Dentro de cada teto: topo-esquerda primeiro, resto depois.
    for teto_largura_rel, teto_altura_rel in (
        (_CELULA_LARGURA_RELATIVA * _INSET_CELULA, _CELULA_ALTURA_RELATIVA * _INSET_CELULA),
        (_TETO_RELAXADO_LARGURA, _TETO_RELAXADO_ALTURA),
    ):
        teto_largura_px = round(teto_largura_rel * largura_img)
        teto_altura_px = round(teto_altura_rel * altura_img)
        for ancora in (_ANCORA_TOPO_ESQUERDA, None):
            retangulo = _maior_retangulo_livre(
                _restringir_a_ancora(mascara_livre, ancora),
                largura_minima_px,
                teto_largura_px,
                teto_altura_px,
            )
            if retangulo is None:
                continue

            # Centraliza no vao livre REAL (mascara inteira, nao a da
            # ancora) - fica melhor posicionado sem sair do canto.
            x0, y0, largura_px, altura_px = _centralizar_vertical(mascara_livre, retangulo)
            if largura_px >= largura_minima_px and altura_px >= altura_minima_px:
                return RegiaoSugerida(
                    x=x0 / largura_img,
                    y=y0 / altura_img,
                    largura=largura_px / largura_img,
                    altura=altura_px / altura_img,
                )

    return None


def _restringir_a_ancora(livre: np.ndarray, ancora: tuple | None) -> np.ndarray:
    """Zera tudo fora da regiao ancora (fracao da pagina) - a busca so
    enxerga aquele canto. `None` = pagina inteira."""
    if ancora is None:
        return livre
    altura_img, largura_img = livre.shape
    ax0, ay0, ax1, ay1 = ancora
    restrita = np.zeros_like(livre)
    y0, y1 = round(ay0 * altura_img), round(ay1 * altura_img)
    x0, x1 = round(ax0 * largura_img), round(ax1 * largura_img)
    restrita[y0:y1, x0:x1] = livre[y0:y1, x0:x1]
    return restrita


def _rasterizar_e_classificar(conteudo_pdf: bytes, numero_pagina: int) -> np.ndarray:
    """Renderiza a pagina em baixa resolucao e devolve uma mascara 0/1
    (uint8) onde 1 = pixel livre (branco ou linha fina cobrivel)."""
    documento = fitz.open(stream=conteudo_pdf, filetype="pdf")
    try:
        pagina = documento[numero_pagina - 1]
        escala = _RESOLUCAO_ANALISE / max(pagina.rect.width, pagina.rect.height)
        pixmap = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), colorspace=fitz.csGRAY)
        imagem = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width)
    finally:
        documento.close()

    _, tinta = cv2.threshold(imagem, _LIMIAR_TINTA, 255, cv2.THRESH_BINARY_INV)
    # Remove linhas ANTES da dilatacao (dilatar primeiro grudaria a linha
    # nos blocos vizinhos e a analise de componentes ficaria imprecisa).
    tinta = _remover_linhas(tinta)
    if _MARGEM_TINTA_PX > 0:
        kernel = np.ones((_MARGEM_TINTA_PX * 2 + 1, _MARGEM_TINTA_PX * 2 + 1), np.uint8)
        tinta = cv2.dilate(tinta, kernel)

    return (tinta == 0).astype(np.uint8)


def _remover_linhas(tinta: np.ndarray) -> np.ndarray:
    """Zera na mascara de tinta os componentes que sao claramente linha
    (moldura externa, cotas, chamadas, eixos) - o carimbo pode ficar por
    cima deles. Mantem tudo que tem cara de conteudo: textos, valores de
    cota, hachura, corpo das vistas, quadro de legenda.
    """
    altura_img, largura_img = tinta.shape
    lado_maior = max(altura_img, largura_img)
    quantidade, rotulos, stats, _ = cv2.connectedComponentsWithStats(tinta, connectivity=8)

    limpo = tinta.copy()
    for i in range(1, quantidade):  # 0 = fundo
        largura = int(stats[i, cv2.CC_STAT_WIDTH])
        altura = int(stats[i, cv2.CC_STAT_HEIGHT])
        area = int(stats[i, cv2.CC_STAT_AREA])
        preenchimento = area / (largura * altura) if largura * altura else 1.0
        diagonal = (largura**2 + altura**2) ** 0.5

        e_moldura = (
            largura >= _MOLDURA_LADO_MIN_RELATIVO * largura_img
            and altura >= _MOLDURA_LADO_MIN_RELATIVO * altura_img
            and preenchimento <= _MOLDURA_PREENCHIMENTO_MAX
        )
        e_traco_fino = (
            diagonal >= _LINHA_COMPRIMENTO_MIN_RELATIVO * lado_maior
            and min(largura, altura) <= _LINHA_ESPESSURA_MAX_PX
        )
        if e_moldura or e_traco_fino:
            limpo[rotulos == i] = 0

    return limpo


def _maior_retangulo_livre(
    livre: np.ndarray, largura_minima_px: int, largura_maxima_px: int, altura_maxima_px: int
) -> tuple[int, int, int, int] | None:
    """Maior retangulo livre (1 = livre) com largura em
    [largura_minima_px, largura_maxima_px] e altura <= altura_maxima_px,
    via "maior retangulo em histograma" linha a linha. Retorna
    (x0, y0, largura, altura) em pixels, ou None.
    """
    altura_img, largura_img = livre.shape
    alturas = np.zeros(largura_img, dtype=np.int32)
    melhor_area = 0
    melhor: tuple[int, int, int, int] | None = None

    for y in range(altura_img):
        alturas = np.where(livre[y] > 0, alturas + 1, 0)
        # Limita a altura de cada barra ao teto -> nenhum retangulo mais
        # alto que a celula de dobra.
        alturas_no_teto = np.minimum(alturas, altura_maxima_px)
        x0, largura, area, altura = _maior_retangulo_no_histograma(
            alturas_no_teto, largura_minima_px, largura_maxima_px
        )
        if area > melhor_area:
            melhor_area = area
            melhor = (x0, y - altura + 1, largura, altura)

    return melhor


def _maior_retangulo_no_histograma(
    alturas: np.ndarray, largura_minima_px: int, largura_maxima_px: int
) -> tuple[int, int, int, int]:
    """Maior retangulo num histograma com largura em [min, max] (pilha
    monotonica, O(n)). Quando o vao livre e mais largo que o teto, usa uma
    janela do tamanho do teto CENTRADA no vao. Retorna
    (x0, largura, area, altura); area = 0 se nada servir.
    """
    pilha: list[int] = []
    melhor = (0, 0, 0, 0)
    n = len(alturas)

    for i in range(n + 1):
        h_atual = alturas[i] if i < n else 0
        while pilha and alturas[pilha[-1]] >= h_atual:
            topo = pilha.pop()
            altura = int(alturas[topo])
            esquerda = pilha[-1] + 1 if pilha else 0
            largura_vao = i - esquerda
            if largura_vao < largura_minima_px:
                continue
            largura = min(largura_vao, largura_maxima_px)
            x0 = esquerda + (largura_vao - largura) // 2
            area = altura * largura
            if area > melhor[2]:
                melhor = (x0, largura, area, altura)
        pilha.append(i)

    return melhor


def _centralizar_vertical(
    livre: np.ndarray, retangulo: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    """Centra o retangulo (que pode ter sido "grudado" no fim de um vao
    livre alto por causa do teto de altura) dentro do vao livre real das
    suas colunas - pra caixa nao nascer encostada numa borda do vao."""
    x0, y0, largura, altura = retangulo
    altura_img = livre.shape[0]
    linha_livre = livre[:, x0 : x0 + largura].min(axis=1)  # 1 onde TODAS as colunas do rect estao livres

    topo = y0
    while topo > 0 and linha_livre[topo - 1]:
        topo -= 1
    base = y0 + altura
    while base < altura_img and linha_livre[base]:
        base += 1

    y0 = topo + (base - topo - altura) // 2
    return (x0, y0, largura, altura)
