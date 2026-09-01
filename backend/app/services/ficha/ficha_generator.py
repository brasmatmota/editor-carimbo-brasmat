"""
Geracao da Ficha de Producao em PDF (PyMuPDF).

Renderizador inicial: um desenho tecnico esquematico, SEM ESCALA, da
bucha em corte longitudinal (retangulo externo + furo central + hachura),
com as tres cotas (diametro externo, furo, comprimento), um bloco de
notas e uma zona reservada para o carimbo.

As cotas desenhadas sao EXATAMENTE `spec.dimensoes` - a medida final do
cliente. Este modulo nao calcula sobremetal (ver app/ficha/schema.py).

Mesma convencao de `app/services/pdf/pdf_writer.py`: trabalha com bytes,
nao conhece storage nem banco. A folha e criada do zero (nao ha PDF de
origem), unico ponto do sistema que gera uma pagina em branco.

O usuario pode pedir para trocar isto por uma "ficha estruturada"
(formulario) no futuro: basta um novo `gerar_ficha` com a mesma
assinatura - o dominio (schema.py) e o resto do fluxo nao mudam.
"""
import math
from datetime import date

import fitz

from app.ficha.schema import (
    CARIMBO_ALTURA_PT,
    CARIMBO_LARGURA_PT,
    CARIMBO_X0_PT,
    CARIMBO_Y0_PT,
    FICHA_ALTURA_PT,
    FICHA_LARGURA_PT,
    EspecificacaoBucha,
    ZonaCarimbo,
    zona_carimbo_padrao,
)

_MARGEM = 22.0
_PRETO = (0, 0, 0)
_CINZA = (0.45, 0.45, 0.45)
_CINZA_CLARO = (0.65, 0.65, 0.65)
_TRACEJADO = "[3 3] 0"
_TRACO_PONTO = "[6 2 1 2] 0"  # linha de centro

# Area onde a bucha e desenhada (dentro dela ainda sobra espaco para as
# cotas: ~64 pt a esquerda para o diametro externo, ~54 pt embaixo para
# o comprimento, ~46 pt a direita para o furo).
# A direita para em 512: a coluna de identificacao comeca em ~556.
_DESENHO_X0, _DESENHO_Y0, _DESENHO_X1, _DESENHO_Y1 = 26.0, 96.0, 512.0, 470.0
_AREA_PECA = fitz.Rect(_DESENHO_X0 + 82, _DESENHO_Y0 + 20, _DESENHO_X1 - 60, _DESENHO_Y1 - 54)
_ALTURA_MIN_PECA = 46.0  # peca fina o suficiente ainda precisa ser legivel


def gerar_ficha(spec: EspecificacaoBucha, codigo_interno: str) -> tuple[bytes, ZonaCarimbo]:
    """Bytes do PDF da ficha + o retangulo reservado ao carimbo."""
    documento = fitz.open()
    pagina = documento.new_page(width=FICHA_LARGURA_PT, height=FICHA_ALTURA_PT)

    _moldura_e_titulo(pagina, spec)
    _zona_carimbo(pagina)
    _bloco_identificacao(pagina, spec, codigo_interno)
    _desenhar_peca(pagina, spec)
    _bloco_notas(pagina, spec)

    dados = documento.tobytes()
    documento.close()
    return dados, zona_carimbo_padrao()


# --------------------------------------------------------------------------- #
# Blocos de texto / moldura
# --------------------------------------------------------------------------- #
def _texto(
    pagina: "fitz.Page",
    retangulo: "fitz.Rect",
    conteudo: str,
    *,
    tamanho: float = 8.0,
    negrito: bool = False,
    cor: tuple[float, float, float] = _PRETO,
    alinhamento: int = fitz.TEXT_ALIGN_LEFT,
    rotacao: int = 0,
) -> None:
    # insert_textbox nao desenha nada (falha silenciosa) se a altura nao
    # comporta uma linha da fonte - garante o minimo, esticando para
    # baixo (ver o mesmo cuidado em services/pdf/pdf_writer.py).
    if rotacao in (0, 180):
        retangulo = fitz.Rect(
            retangulo.x0, retangulo.y0, retangulo.x1, max(retangulo.y1, retangulo.y0 + tamanho * 1.8)
        )
    pagina.insert_textbox(
        retangulo,
        conteudo,
        fontsize=tamanho,
        fontname="hebo" if negrito else "helv",
        color=cor,
        align=alinhamento,
        rotate=rotacao,
    )


def _moldura_e_titulo(pagina: "fitz.Page", spec: EspecificacaoBucha) -> None:
    forma = pagina.new_shape()
    forma.draw_rect(fitz.Rect(_MARGEM, _MARGEM, FICHA_LARGURA_PT - _MARGEM, FICHA_ALTURA_PT - _MARGEM))
    forma.draw_line(fitz.Point(_MARGEM, 52), fitz.Point(FICHA_LARGURA_PT - _MARGEM, 52))
    forma.finish(color=_PRETO, width=1.0)
    forma.commit()

    _texto(
        pagina,
        fitz.Rect(_MARGEM + 8, 27, FICHA_LARGURA_PT - _MARGEM - 8, 49),
        "FICHA DE PRODUÇÃO  |  BUCHA DE METAL DURO",
        tamanho=14,
        negrito=True,
    )
    _texto(
        pagina,
        fitz.Rect(FICHA_LARGURA_PT - _MARGEM - 220, 33, FICHA_LARGURA_PT - _MARGEM - 8, 49),
        spec.selo_acabamento(),
        tamanho=11,
        negrito=True,
        alinhamento=fitz.TEXT_ALIGN_RIGHT,
    )


def _zona_carimbo(pagina: "fitz.Page") -> None:
    retangulo = fitz.Rect(
        CARIMBO_X0_PT, CARIMBO_Y0_PT,
        CARIMBO_X0_PT + CARIMBO_LARGURA_PT, CARIMBO_Y0_PT + CARIMBO_ALTURA_PT,
    )
    forma = pagina.new_shape()
    forma.draw_rect(retangulo)
    forma.finish(color=_CINZA_CLARO, width=0.8, dashes=_TRACEJADO)
    forma.commit()
    _texto(
        pagina,
        fitz.Rect(retangulo.x0 + 3, retangulo.y0 + 2, retangulo.x1 - 3, retangulo.y0 + 12),
        "ÁREA DO CARIMBO",
        tamanho=6.5,
        cor=_CINZA_CLARO,
    )


def _bloco_identificacao(pagina: "fitz.Page", spec: EspecificacaoBucha, codigo_interno: str) -> None:
    """Coluna direita, abaixo da zona do carimbo: identificacao da peca
    (nao os dados do pedido - esses vem pelo carimbo)."""
    x0 = CARIMBO_X0_PT
    x1 = FICHA_LARGURA_PT - _MARGEM
    y = CARIMBO_Y0_PT + CARIMBO_ALTURA_PT + 16

    linhas: list[tuple[str, str]] = [
        ("CÓDIGO INTERNO", codigo_interno),
        ("MATERIAL", f"Metal duro {spec.grade}".strip()),
        ("ACABAMENTO", spec.selo_acabamento()),
        ("DATA DE EMISSÃO", date.today().strftime("%d/%m/%Y")),
    ]
    for rotulo, valor in linhas:
        _texto(pagina, fitz.Rect(x0, y, x1, y + 12), rotulo, tamanho=6.5, cor=_CINZA)
        _texto(pagina, fitz.Rect(x0, y + 11, x1, y + 32), valor or "-", tamanho=9.5, negrito=True)
        y += 34

    _texto(pagina, fitz.Rect(x0, y, x1, y + 12), "DESCRIÇÃO DO CLIENTE", tamanho=6.5, cor=_CINZA)
    _texto(
        pagina,
        fitz.Rect(x0, y + 11, x1, y + 64),
        f'"{spec.descricao_cliente}"',
        tamanho=8.5,
    )
    y += 74

    forma = pagina.new_shape()
    forma.draw_rect(fitz.Rect(x0, y, x1, y + 20))
    forma.finish(color=_PRETO, width=0.8, fill=(0.93, 0.93, 0.93))
    forma.commit()
    _texto(
        pagina,
        fitz.Rect(x0, y + 5, x1, y + 18),
        "DESENHO SEM ESCALA",
        tamanho=9,
        negrito=True,
        alinhamento=fitz.TEXT_ALIGN_CENTER,
    )


def _bloco_notas(pagina: "fitz.Page", spec: EspecificacaoBucha) -> None:
    x0, x1 = _MARGEM + 6, CARIMBO_X0_PT - 16
    y = _DESENHO_Y1 + 6

    _texto(pagina, fitz.Rect(x0, y, x1, y + 12), "NOTAS DE PRODUÇÃO", tamanho=7, cor=_CINZA)
    y += 14

    linhas = list(spec.notas_producao())
    nota_furo = spec.nota_furo()
    if nota_furo:
        linhas.append(nota_furo)
    if spec.observacoes:
        linhas.append(f"Observações: {spec.observacoes}")

    for linha in linhas:
        _texto(pagina, fitz.Rect(x0, y, x1, y + 26), f"-  {linha}", tamanho=8.5)
        y += 14


# --------------------------------------------------------------------------- #
# Desenho da bucha (corte longitudinal) + cotas
# --------------------------------------------------------------------------- #
def _formatar_mm(valor: float) -> str:
    texto = f"{valor:.2f}"
    if texto.endswith("0"):  # 20.00 -> 20.0 ; 20.50 -> 20.5
        texto = texto[:-1]
    return texto.replace(".", ",")


def _seta(forma: "fitz.Shape", ponta: "fitz.Point", angulo_graus: float, tamanho: float = 5.0) -> None:
    """Ponta de seta aberta (duas farpas) apontando na direcao dada."""
    for delta in (152, -152):
        rad = math.radians(angulo_graus + delta)
        forma.draw_line(
            ponta,
            fitz.Point(ponta.x + tamanho * math.cos(rad), ponta.y + tamanho * math.sin(rad)),
        )


def _hachurar(forma: "fitz.Shape", retangulo: "fitz.Rect", espaco: float = 5.0) -> None:
    """Linhas a 45° (x + y = c) clipadas ao retangulo - hachura de corte."""
    c = retangulo.x0 + retangulo.y0
    c_max = retangulo.x1 + retangulo.y1
    while c <= c_max:
        pontos: list[tuple[float, float]] = []
        for x in (retangulo.x0, retangulo.x1):
            y = c - x
            if retangulo.y0 <= y <= retangulo.y1:
                pontos.append((x, y))
        for y in (retangulo.y0, retangulo.y1):
            x = c - y
            if retangulo.x0 <= x <= retangulo.x1:
                pontos.append((x, y))
        if len(pontos) >= 2:
            forma.draw_line(fitz.Point(*pontos[0]), fitz.Point(*pontos[1]))
        c += espaco


def _desenhar_peca(pagina: "fitz.Page", spec: EspecificacaoBucha) -> None:
    dim = spec.dimensoes
    escala = min(_AREA_PECA.width / dim.comprimento, _AREA_PECA.height / dim.externo)
    largura = dim.comprimento * escala
    altura = dim.externo * escala
    altura_furo = dim.interno * escala
    if altura < _ALTURA_MIN_PECA:  # peca muito fina - engorda so na vertical, furo junto
        fator = _ALTURA_MIN_PECA / altura
        altura *= fator
        altura_furo *= fator

    centro_x = _AREA_PECA.x0 + _AREA_PECA.width / 2
    centro_y = _AREA_PECA.y0 + _AREA_PECA.height / 2
    esquerda, direita = centro_x - largura / 2, centro_x + largura / 2
    topo, base = centro_y - altura / 2, centro_y + altura / 2
    topo_furo, base_furo = centro_y - altura_furo / 2, centro_y + altura_furo / 2

    forma = pagina.new_shape()

    # Paredes hachuradas (entre o furo e o diametro externo).
    if altura_furo > 0:
        _hachurar(forma, fitz.Rect(esquerda, topo, direita, topo_furo))
        _hachurar(forma, fitz.Rect(esquerda, base_furo, direita, base))
    else:
        _hachurar(forma, fitz.Rect(esquerda, topo, direita, base))
    forma.finish(color=_CINZA_CLARO, width=0.4)

    # Contorno externo + linhas do furo.
    forma.draw_rect(fitz.Rect(esquerda, topo, direita, base))
    if altura_furo > 0:
        forma.draw_line(fitz.Point(esquerda, topo_furo), fitz.Point(direita, topo_furo))
        forma.draw_line(fitz.Point(esquerda, base_furo), fitz.Point(direita, base_furo))
    forma.finish(color=_PRETO, width=1.1)

    # Linha de centro.
    forma.draw_line(fitz.Point(esquerda - 14, centro_y), fitz.Point(direita + 14, centro_y))
    forma.finish(color=_CINZA, width=0.6, dashes=_TRACO_PONTO)

    # --- Cotas -----------------------------------------------------------
    forma.draw_line(fitz.Point(esquerda, base + 6), fitz.Point(esquerda, base + 30))
    forma.draw_line(fitz.Point(direita, base + 6), fitz.Point(direita, base + 30))
    linha_comp_y = base + 24
    forma.draw_line(fitz.Point(esquerda, linha_comp_y), fitz.Point(direita, linha_comp_y))
    _seta(forma, fitz.Point(esquerda, linha_comp_y), 0)
    _seta(forma, fitz.Point(direita, linha_comp_y), 180)

    cota_ext_x = esquerda - 24
    forma.draw_line(fitz.Point(esquerda - 6, topo), fitz.Point(cota_ext_x - 6, topo))
    forma.draw_line(fitz.Point(esquerda - 6, base), fitz.Point(cota_ext_x - 6, base))
    forma.draw_line(fitz.Point(cota_ext_x, topo), fitz.Point(cota_ext_x, base))
    _seta(forma, fitz.Point(cota_ext_x, topo), 90)
    _seta(forma, fitz.Point(cota_ext_x, base), 270)

    cota_furo_x = direita + 22
    if altura_furo > 0:
        forma.draw_line(fitz.Point(direita + 4, topo_furo), fitz.Point(cota_furo_x + 6, topo_furo))
        forma.draw_line(fitz.Point(direita + 4, base_furo), fitz.Point(cota_furo_x + 6, base_furo))
        forma.draw_line(fitz.Point(cota_furo_x, topo_furo), fitz.Point(cota_furo_x, base_furo))
        _seta(forma, fitz.Point(cota_furo_x, topo_furo), 90)
        _seta(forma, fitz.Point(cota_furo_x, base_furo), 270)

    forma.finish(color=_PRETO, width=0.8)
    forma.commit()

    # --- Textos das cotas ----------------------------------------------
    _texto(
        pagina,
        fitz.Rect(esquerda, linha_comp_y + 3, direita, linha_comp_y + 18),
        f"COMP {_formatar_mm(dim.comprimento)}",
        tamanho=8.5,
        negrito=True,
        alinhamento=fitz.TEXT_ALIGN_CENTER,
    )
    _texto(
        pagina,
        fitz.Rect(_MARGEM + 2, centro_y - 8, cota_ext_x - 5, centro_y + 8),
        f"Ø ext {_formatar_mm(dim.externo)}",
        tamanho=8.5,
        negrito=True,
        alinhamento=fitz.TEXT_ALIGN_RIGHT,
    )
    if altura_furo > 0:
        _texto(
            pagina,
            fitz.Rect(cota_furo_x + 6, centro_y - 8, _DESENHO_X1 + 24, centro_y + 8),
            f"Ø furo {_formatar_mm(dim.interno)}",
            tamanho=8.5,
            negrito=True,
        )

    _texto(
        pagina,
        fitz.Rect(_AREA_PECA.x0, _DESENHO_Y1 - 42, _AREA_PECA.x1, _DESENHO_Y1 - 30),
        "Medidas em milímetros  -  desenho sem escala",
        tamanho=7,
        cor=_CINZA,
        alinhamento=fitz.TEXT_ALIGN_CENTER,
    )
