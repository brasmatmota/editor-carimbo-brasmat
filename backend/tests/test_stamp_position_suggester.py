"""Testes do posicionamento automatico do carimbo (visao computacional).

Primeiro teste da `services/vision` - antes disso o endpoint
`GET /desenhos/{id}/sugestao-posicao` nao tinha cobertura nenhuma.

Regras (Vinicius, 2026-09-03):
- teto de tamanho = celula de dobra da A4 (3x2) -> ~1/3 x 1/2 da pagina;
- linha fina (moldura/cota/eixo) pode ficar por baixo do carimbo;
- se nao couber legivel, devolve None e quem chama usa a posicao padrao.
"""
import fitz
import numpy as np

from app.services.vision.stamp_position_suggester import (
    _CELULA_ALTURA_RELATIVA,
    _CELULA_LARGURA_RELATIVA,
    _INSET_CELULA,
    _remover_linhas,
    sugerir_posicao,
)

_A4_PAISAGEM = (842.0, 595.0)
_TETO_LARGURA = _CELULA_LARGURA_RELATIVA * _INSET_CELULA  # ~0.30
_TETO_ALTURA = _CELULA_ALTURA_RELATIVA * _INSET_CELULA  # ~0.45


def _pdf(
    *,
    moldura: bool = True,
    blocos: tuple = (),
    linhas: tuple = (),
    tamanho: tuple[float, float] = _A4_PAISAGEM,
) -> bytes:
    """Pagina A4 com moldura opcional, blocos densos (retangulos preenchidos,
    simulam vistas/tabelas/texto) e linhas finas compridas. Regioes em
    fracao da pagina (x, y, largura, altura) ou (x1, y1, x2, y2) p/ linhas."""
    largura, altura = tamanho
    documento = fitz.open()
    pagina = documento.new_page(width=largura, height=altura)
    if moldura:
        m = 0.03
        pagina.draw_rect(
            fitz.Rect(m * largura, m * altura, (1 - m) * largura, (1 - m) * altura),
            color=(0, 0, 0),
            width=1,
        )
    for x, y, w, h in blocos:
        pagina.draw_rect(
            fitz.Rect(x * largura, y * altura, (x + w) * largura, (y + h) * altura),
            color=(0, 0, 0),
            fill=(0, 0, 0),
        )
    for x1, y1, x2, y2 in linhas:
        pagina.draw_line(
            fitz.Point(x1 * largura, y1 * altura), fitz.Point(x2 * largura, y2 * altura),
            color=(0, 0, 0), width=1,
        )
    dados = documento.tobytes()
    documento.close()
    return dados


def test_conteudo_a_direita_sugere_a_esquerda_dentro_do_teto() -> None:
    regiao = sugerir_posicao(_pdf(blocos=((0.42, 0.05, 0.53, 0.9),)))

    assert regiao is not None
    assert regiao.x < 0.15  # cai na faixa livre da esquerda
    assert regiao.x + regiao.largura <= 0.42  # nao encosta no conteudo
    assert regiao.largura <= _TETO_LARGURA + 0.02
    assert regiao.altura <= _TETO_ALTURA + 0.02


def test_topo_esquerda_tomado_cai_para_o_outro_lado() -> None:
    # Conteudo cobrindo toda a metade esquerda -> a ancora topo-esquerda
    # nao acha nada, a busca livre pega a direita.
    regiao = sugerir_posicao(_pdf(blocos=((0.0, 0.0, 0.55, 1.0),)))

    assert regiao is not None
    assert regiao.x >= 0.5
    assert regiao.largura <= _TETO_LARGURA + 0.02


def test_pagina_quase_branca_nao_sugere_a_folha_inteira() -> None:
    regiao = sugerir_posicao(_pdf())  # so a moldura

    assert regiao is not None
    assert regiao.largura <= _TETO_LARGURA + 0.02
    assert regiao.altura <= _TETO_ALTURA + 0.02


def test_pagina_toda_ocupada_devolve_none() -> None:
    assert sugerir_posicao(_pdf(moldura=False, blocos=((0.02, 0.02, 0.96, 0.96),))) is None


def test_linha_de_cota_comprida_nao_fragmenta_a_area_livre() -> None:
    # Conteudo a direita + uma linha fina horizontal cruzando a folha toda.
    regiao = sugerir_posicao(
        _pdf(blocos=((0.5, 0.05, 0.45, 0.9),), linhas=((0.05, 0.5, 0.95, 0.5),))
    )

    assert regiao is not None
    assert regiao.x + regiao.largura <= 0.5
    assert regiao.altura >= 0.15  # a linha nao cortou a faixa livre em duas fatias finas


def test_saida_sempre_dentro_dos_limites_da_pagina() -> None:
    for pdf in (
        _pdf(),
        _pdf(blocos=((0.0, 0.0, 0.5, 1.0),)),
        _pdf(blocos=((0.3, 0.3, 0.4, 0.4),)),
        _pdf(tamanho=(595.0, 842.0), blocos=((0.4, 0.1, 0.55, 0.85),)),  # A4 retrato
    ):
        regiao = sugerir_posicao(pdf)
        if regiao is None:
            continue
        assert 0.0 <= regiao.x and 0.0 <= regiao.y
        assert regiao.largura > 0 and regiao.altura > 0
        assert regiao.x + regiao.largura <= 1.0 + 1e-6
        assert regiao.y + regiao.altura <= 1.0 + 1e-6


def test_remover_linhas_tira_moldura_e_traco_fino_mantem_bloco() -> None:
    mascara = np.zeros((353, 500), np.uint8)
    # moldura (retangulo oco perto das bordas)
    mascara[5:348, 5] = 255
    mascara[5:348, 494] = 255
    mascara[5, 5:495] = 255
    mascara[347, 5:495] = 255
    # linha fina comprida, sem tocar em nada (cota / eixo isolado)
    mascara[300, 20:480] = 255
    # bloco denso (vista / tabela / texto)
    mascara[80:140, 200:320] = 255

    limpo = _remover_linhas(mascara)

    assert limpo[5, 250] == 0  # aresta da moldura removida
    assert limpo[300, 250] == 0  # linha fina removida
    assert limpo[110, 260] == 255  # bloco denso preservado
