"""
Gravacao do carimbo no PDF.

Responsabilidade unica: dado um TemplateCarimbo (app/stamp/schema.py)
preenchido com valores e uma posicao/tamanho confirmados pelo usuario,
desenhar o carimbo (linhas, textos, bordas) diretamente no PDF via
PyMuPDF. Este modulo NUNCA decide a posicao - apenas recebe a posicao
ja validada pelo usuario e desenha.

Trabalha com bytes (nao caminhos de disco): o PDF de origem vem do
Supabase Storage e o resultado tambem e salvo la (ver app/storage) -
este modulo nao sabe nada sobre onde os arquivos moram.
"""
from datetime import datetime
from typing import TypedDict

import fitz

from app.stamp.schema import TemplateCarimbo


class PontoRelativo(TypedDict):
    x: float
    y: float


class RecorteDesenho(TypedDict):
    """Formato desacoplado do model ORM (Recorte) - mesma convencao de
    MarcacaoDesenho: este modulo nao conhece SQLAlchemy."""

    pagina: int
    origem_x: float
    origem_y: float
    origem_largura: float
    origem_altura: float
    destino_x: float
    destino_y: float
    apagar_origem: bool


class MarcacaoDesenho(TypedDict):
    """Formato desacoplado do model ORM (Marcacao) - mesma convencao de
    `posicao: dict` em gravar_carimbo: este modulo nao conhece SQLAlchemy,
    so dicts/TypedDicts, para nao acoplar a camada de escrita de PDF ao
    banco.
    """

    pagina: int
    tipo: str  # "grifo" ou "rabisco"
    pontos: list[PontoRelativo]
    espessura: float


# Grifo: reta cinza translucida, estilo marca-texto. Rabisco: traco
# vermelho solido, estilo caneta de revisao (Acrobat/Paint).
_ESTILO_MARCACAO: dict[str, tuple[tuple[float, float, float], float]] = {
    "grifo": ((0.5, 0.5, 0.5), 0.4),
    "rabisco": ((0.85, 0.1, 0.1), 1.0),
}

# Alinhamento do CONTEUDO do carimbo (Layout.alinhamento) -> alinhamento
# de texto do PyMuPDF DENTRO de cada celula. Sozinho isso nao bastaria
# (cada celula de coluna tem a largura do campo MAIS LARGO daquela
# coluna - sem isso, campos curtos ficariam alinhados a esquerda dentro
# da propria celula mesmo com "direita" selecionado); combinado com
# `_offset_alinhamento` (que desloca o bloco de colunas inteiro contra a
# parede da caixa), os dois juntos fazem cada LINHA alinhar de verdade
# contra a parede - igual paragrafo do Word - em vez de so mover o bloco
# como se fosse uma unidade rigida.
_ALINHAMENTO_TEXTO: dict[str, int] = {
    "esquerda": fitz.TEXT_ALIGN_LEFT,
    "centro": fitz.TEXT_ALIGN_CENTER,
    "direita": fitz.TEXT_ALIGN_RIGHT,
}

_MARGEM_INTERNA_PONTOS = 1.5
_TAMANHO_FONTE_MINIMO = 4.0
_BORDA_TRACEJADA = "[3 3] 0"
# insert_textbox precisa de ~1.67x o tamanho da fonte de altura pra
# caber uma linha (medido empiricamente com fitz - bem mais que o
# "espacamento simples" ingenuo de 1.2x) - 1.75x da uma folga pequena
# de seguranca em cima disso.
_ESPACAMENTO_ENTRE_LINHAS = 1.75
# Espaco extra ENTRE colunas (alem da margem de cada campo - ver
# _MARGEM_INTERNA_PONTOS) - sem isso (Vinicius, 2026-08-13), o campo de uma
# coluna podia encostar/emendar visualmente no texto da coluna vizinha,
# especialmente depois da margem de seguranca do texto ter sido apertada.
_ESPACO_ENTRE_COLUNAS_PONTOS = 3.0
# Rotulo (ex: "CÓD") desenhado menor que o valor (ex: "CF058254 V") - a
# informacao que importa de verdade fica maior/mais legivel, e o
# rotulo (so contexto) ocupa menos espaco (pedido do Vinicius, 2026-08-13).
_FRACAO_FONTE_ROTULO = 0.72
# Ascender da Helvetica (fracao do tamanho da fonte) - usado pra alinhar
# a linha de base do rotulo (fonte menor) com a do valor (fonte maior)
# quando os dois sao desenhados lado a lado (ver _desenhar_rotulo_e_valor).
_ASCENDER_HELV = fitz.Font("helv").ascender
# Margem de seguranca (5%) usada so na ESTIMATIVA de largura de coluna
# (_largura_necessaria, que decide o tamanho de fonte candidato durante
# a busca binaria em _organizar_em_colunas - nao precisa ser exata, so
# "boa o suficiente" pra escolher um tamanho razoavel). O retangulo de
# desenho de verdade de cada campo (rotulo+valor, ver
# _medir_rotulo_e_valor/_largura_real_necessaria) NAO usa mais essa
# folga - usa uma busca real (insert_textbox como juiz), porque a
# divergencia entre essa estimativa e o que insert_textbox precisa de
# verdade pode ser bem maior que 5% pra texto acentuado (confirmado
# empiricamente, ver _cabe_em_uma_linha) e nao da pra cobrir isso com
# uma folga fixa. A quebra de linha do proprio insert_textbox pode divergir um
# pouco da estimativa de get_text_length - sem essa folga, um campo
# justo demais quebra no meio da palavra em vez de so encolher. Era 10%
# (Vinicius, 2026-08-13: a fonte encolhia bem antes da borda tracejada
# chegar perto do fim do texto, sobrando uma folga visivel sem
# necessidade), depois 3% (curta demais pra duas medidas somadas -
# rotulo+valor -, chegou a fazer o texto de uma coluna emendar no da
# coluna vizinha) - 5% e o meio-termo.
_MARGEM_SEGURANCA_TEXTO = 0.95
# Aumentado de 5.0 pra 7.0 (pedido do Vinicius, 2026-08-13): 5pt nao ficava
# legivel no desenho impresso.
_TAMANHO_FONTE_RODAPE = 7.0
_ESPACO_RODAPE_BORDA_PONTOS = 1.5
_ALTURA_RODAPE_PONTOS = _TAMANHO_FONTE_RODAPE * _ESPACAMENTO_ENTRE_LINHAS
# Margem de seguranca alem da largura do proprio rodape, pra nao colar
# nem na borda tracejada nem no texto do ultimo campo quando desenhado
# por dentro da caixa.
_FOLGA_MINIMA_RODAPE_PONTOS = 2.0
# Bisseccoes da busca binaria de tamanho de fonte em _organizar_em_colunas
# - 60 e bem mais que o necessario pra precisao imperceptivel ao olho,
# mas o custo por iteracao e minimo (so aritmetica).
_MAX_TENTATIVAS_ENCAIXE = 60


# Zoom aplicado ao "tirar a foto" da area de origem de um recorte antes
# de colar em outro lugar (ver aplicar_recortes) - 3x equivale a ~216
# DPI (PDF trabalha a 72 DPI nativamente), nitido o suficiente pra colar
# em cima de um desenho tecnico sem ficar borrado, sem gerar uma imagem
# gigante desnecessariamente.
_ZOOM_RECORTE = fitz.Matrix(3, 3)


def girar_paginas(conteudo_pdf_entrada: bytes, graus: int) -> bytes:
    """Gira TODAS as paginas `graus` (0/90/180/270, horario) - transformacao
    base do desenho, aplicada ANTES de recortes/carimbo/marcacoes.

    Some `graus` ao `/Rotate` que a pagina ja tiver (`set_rotation` da
    PyMuPDF define o valor absoluto, entao passamos `rotation atual +
    graus`). Depois disso, `page.rect` e `page.derotation_matrix` ja
    refletem a orientacao nova - o resto do modulo (que desenha via
    `* derotation_matrix`) funciona sem mudanca, igual acontece com um PDF
    que ja vem com `/Rotate != 0`. `graus == 0` devolve os bytes intactos.
    """
    if graus % 360 == 0:
        return conteudo_pdf_entrada

    documento = fitz.open(stream=conteudo_pdf_entrada, filetype="pdf")
    try:
        for pagina in documento:
            pagina.set_rotation((pagina.rotation + graus) % 360)
        return documento.tobytes()
    finally:
        documento.close()


def aplicar_recortes(conteudo_pdf_entrada: bytes, recortes: list[RecorteDesenho]) -> bytes:
    """Para cada recorte: tira um "print" (imagem raster) da area de
    origem e cola no destino - roda ANTES do carimbo/marcacoes serem
    desenhados, ja que um recorte edita o proprio desenho original (abre
    espaco pra colocar o carimbo em cima), nao e uma camada por cima dele.

    O conteudo colado vira uma imagem (nao texto/vetor real) - e
    literalmente um recorte de tela da area de origem, por isso a
    posicao original nao precisa mais existir como texto pra o recorte
    "levar" o desenho junto (linhas, hachuras etc. tambem sao copiadas).
    """
    if not recortes:
        return conteudo_pdf_entrada

    documento = fitz.open(stream=conteudo_pdf_entrada, filetype="pdf")
    try:
        recortes_por_pagina: dict[int, list[RecorteDesenho]] = {}
        for recorte in recortes:
            recortes_por_pagina.setdefault(recorte["pagina"], []).append(recorte)

        for numero_pagina, itens in recortes_por_pagina.items():
            if not (1 <= numero_pagina <= documento.page_count):
                continue  # pagina removida do PDF original desde que o recorte foi criado

            pagina = documento[numero_pagina - 1]
            largura_pagina, altura_pagina = pagina.rect.width, pagina.rect.height

            for recorte in itens:
                # Mesma logica de derotation_matrix usada em gravar_carimbo:
                # get_pixmap/insert_image tambem trabalham no sistema de
                # coordenadas CRU da pagina, nao no visual (page.rect) que
                # o frontend usa pra posicionar.
                origem_pagina = (
                    fitz.Rect(
                        recorte["origem_x"] * largura_pagina,
                        recorte["origem_y"] * altura_pagina,
                        (recorte["origem_x"] + recorte["origem_largura"]) * largura_pagina,
                        (recorte["origem_y"] + recorte["origem_altura"]) * altura_pagina,
                    )
                    * pagina.derotation_matrix
                )

                # A "foto" precisa ser tirada ANTES de qualquer alteracao na
                # pagina (incluindo o proprio apagar_origem abaixo, que
                # pintaria a area de branco antes da captura).
                pixmap = pagina.get_pixmap(clip=origem_pagina, matrix=_ZOOM_RECORTE)

                if recorte["apagar_origem"]:
                    shape = pagina.new_shape()
                    shape.draw_rect(origem_pagina)
                    shape.finish(color=None, fill=(1, 1, 1), fill_opacity=1)
                    shape.commit()

                destino_pagina = (
                    fitz.Rect(
                        recorte["destino_x"] * largura_pagina,
                        recorte["destino_y"] * altura_pagina,
                        (recorte["destino_x"] + recorte["origem_largura"]) * largura_pagina,
                        (recorte["destino_y"] + recorte["origem_altura"]) * altura_pagina,
                    )
                    * pagina.derotation_matrix
                )
                pagina.insert_image(destino_pagina, pixmap=pixmap, rotate=pagina.rotation)

        return documento.tobytes()
    finally:
        documento.close()


def gravar_carimbo(
    conteudo_pdf_entrada: bytes,
    template: TemplateCarimbo,
    valores: dict[str, str],
    posicao: dict[str, float | str],
) -> bytes:
    """Desenha o carimbo preenchido no PDF e retorna os bytes do resultado.

    `posicao` traz "pagina" (1-indexado) e x/y/largura/altura relativos
    (0.0-1.0) a pagina - a mesma convencao usada pela caixa editavel no
    frontend. Os campos do template, por sua vez, sao encaixados dentro
    da caixa do carimbo (nao da pagina) conforme o formato dela, o que
    garante escala proporcional ao tamanho escolhido pelo usuario.
    """
    documento = fitz.open(stream=conteudo_pdf_entrada, filetype="pdf")
    try:
        pagina = documento[int(posicao["pagina"]) - 1]
        largura_pagina, altura_pagina = pagina.rect.width, pagina.rect.height

        caixa_x0 = largura_pagina * posicao["x"]
        caixa_y0 = altura_pagina * posicao["y"]
        caixa_largura = largura_pagina * posicao["largura"]
        caixa_altura = altura_pagina * posicao["altura"]

        # Desenhos tecnicos as vezes tem a pagina com /Rotate != 0 (ex:
        # exportacao em retrato girada pra exibir em paisagem). page.rect
        # ja reflete essa rotacao (o que bate com o que o usuario ve e
        # posiciona no frontend), mas draw_rect/insert_textbox trabalham
        # no sistema de coordenadas CRU da pagina (pre-rotacao) - sem
        # aplicar derotation_matrix, o carimbo era inserido fora da area
        # visivel e nunca aparecia. Ver tambem _desenhar_campo.
        #
        # A rotacao livre da caixa (0-360, escolhida pelo usuario) e uma
        # transformacao adicional em cima dessa - desenhamos tudo com o
        # Shape (que permite lote de operacoes + `morph`) girando em
        # torno do centro da caixa, em vez de calcular manualmente a
        # posicao de cada canto rotacionado.
        shape = pagina.new_shape()
        angulo_usuario = posicao.get("rotacao", 0.0) or 0.0
        centro_visual = fitz.Point(
            caixa_x0 + caixa_largura / 2, caixa_y0 + caixa_altura / 2
        )
        pivo = centro_visual * pagina.derotation_matrix
        # `posicao["rotacao"]` e graus em sentido horario (convencao do
        # usuario, igual Excel/PowerPoint) - fitz.Matrix(angulo) gira em
        # sentido anti-horario, por isso o sinal invertido aqui.
        morph = (pivo, fitz.Matrix(-angulo_usuario)) if angulo_usuario else None

        # fundo_branco: pinta o interior da caixa antes de escrever os
        # campos, cobrindo o que tiver do desenho original ali embaixo -
        # por padrao a caixa e transparente (so a borda e desenhada).
        fundo_branco = bool(posicao.get("fundo_branco"))
        shape.draw_rect(
            fitz.Rect(caixa_x0, caixa_y0, caixa_x0 + caixa_largura, caixa_y0 + caixa_altura)
            * pagina.derotation_matrix
        )
        shape.finish(
            color=(0, 0, 0),
            width=1,
            dashes=_BORDA_TRACEJADA,
            fill=(1, 1, 1) if fundo_branco else None,
            fill_opacity=1,
            morph=morph,
        )

        partes = [_partes_do_campo(campo, valores) for campo in template.campos]
        alinhamento = posicao.get("alinhamento") or "esquerda"
        tamanho_fonte, retangulos_locais, espaco_esquerda, espaco_direita = _organizar_em_colunas(
            partes, caixa_largura, caixa_altura, alinhamento
        )
        alinhamento_texto = _ALINHAMENTO_TEXTO.get(alinhamento, fitz.TEXT_ALIGN_LEFT)

        for (rotulo, valor), retangulo_local in zip(partes, retangulos_locais):
            campo_rect = retangulo_local + (caixa_x0, caixa_y0, caixa_x0, caixa_y0)
            _desenhar_campo(shape, pagina, rotulo, valor, campo_rect, tamanho_fonte, morph, alinhamento_texto)

        posicao_rodape = posicao.get("posicao_rodape") or "automatico"
        _desenhar_rodape_data_gravacao(
            shape, pagina, caixa_x0, caixa_y0, caixa_largura, caixa_altura, morph,
            alinhamento, espaco_esquerda, espaco_direita, posicao_rodape,
        )

        shape.commit()
        return documento.tobytes()
    finally:
        documento.close()


def gravar_marcacoes(conteudo_pdf_entrada: bytes, marcacoes: list[MarcacaoDesenho]) -> bytes:
    """Desenha grifos/rabiscos no PDF e retorna os bytes do resultado.

    Assim como gravar_carimbo, nunca decide onde as marcacoes vao - so
    desenha os pontos ja confirmados pelo usuario (ver
    app/models/marcacao.py). Os pontos sao relativos (0.0-1.0) a pagina
    de cada marcacao, mesma convencao da caixa do carimbo.
    """
    if not marcacoes:
        return conteudo_pdf_entrada

    documento = fitz.open(stream=conteudo_pdf_entrada, filetype="pdf")
    try:
        marcacoes_por_pagina: dict[int, list[MarcacaoDesenho]] = {}
        for marcacao in marcacoes:
            marcacoes_por_pagina.setdefault(marcacao["pagina"], []).append(marcacao)

        for numero_pagina, itens in marcacoes_por_pagina.items():
            if not (1 <= numero_pagina <= documento.page_count):
                continue  # pagina removida do PDF original desde que a marcacao foi criada

            pagina = documento[numero_pagina - 1]
            largura_pagina, altura_pagina = pagina.rect.width, pagina.rect.height
            shape = pagina.new_shape()

            for marcacao in itens:
                cor, opacidade = _ESTILO_MARCACAO[marcacao["tipo"]]
                pontos_pagina = [
                    fitz.Point(ponto["x"] * largura_pagina, ponto["y"] * altura_pagina)
                    * pagina.derotation_matrix
                    for ponto in marcacao["pontos"]
                ]
                shape.draw_polyline(pontos_pagina)
                # closePath=False: shape.finish fecha o caminho por padrao,
                # o que desenhava uma linha extra de volta ao ponto inicial
                # (visivel principalmente no rabisco, com 3+ pontos - um
                # "V" de 2 segmentos virava um triangulo fechado).
                shape.finish(
                    color=cor,
                    width=marcacao["espessura"],
                    stroke_opacity=opacidade,
                    lineCap=1,
                    lineJoin=1,
                    closePath=False,
                )

            shape.commit()

        return documento.tobytes()
    finally:
        documento.close()


def _partes_do_campo(campo, valores: dict[str, str]) -> tuple[str, str]:
    """(rotulo, valor) do campo - valor pode vir vazio (campo sem
    informacao ainda), rotulo sempre presente. Mantidos separados (em
    vez de uma unica string "ROTULO: valor") porque sao desenhados em
    tamanhos de fonte diferentes - ver _FRACAO_FONTE_ROTULO."""
    return campo.rotulo, valores.get(campo.chave, "")


def _largura_necessaria(rotulo: str, valor: str, tamanho_fonte: float) -> float:
    """Estimativa RAPIDA de quanto espaco o campo precisa - usada so pra
    escolher o tamanho de fonte candidato durante a busca binaria em
    _organizar_em_colunas (ver _MARGEM_SEGURANCA_TEXTO). O desenho de
    verdade de cada campo mede a largura real via
    _medir_rotulo_e_valor/_largura_real_necessaria, nao esta estimativa."""
    if valor:
        tamanho_rotulo = tamanho_fonte * _FRACAO_FONTE_ROTULO
        largura_rotulo = fitz.get_text_length(f"{rotulo}: ", fontname="helv", fontsize=tamanho_rotulo)
        largura_valor = fitz.get_text_length(valor, fontname="helv", fontsize=tamanho_fonte)
        largura_texto = (largura_rotulo + largura_valor) / _MARGEM_SEGURANCA_TEXTO
    else:
        largura_texto = fitz.get_text_length(rotulo, fontname="helv", fontsize=tamanho_fonte) / _MARGEM_SEGURANCA_TEXTO
    return largura_texto + _MARGEM_INTERNA_PONTOS * 2


def _agrupar_em_colunas(quantidade_campos: int, linhas_por_coluna: int) -> list[list[int]]:
    """Agrupa indices em colunas preenchidas de cima pra baixo primeiro
    (como texto em colunas de jornal/Word): os primeiros `linhas_por_coluna`
    campos formam a coluna 0, os proximos formam a coluna 1 a direita, e
    assim por diante.
    """
    return [
        list(range(inicio, min(inicio + linhas_por_coluna, quantidade_campos)))
        for inicio in range(0, quantidade_campos, linhas_por_coluna)
    ]


def _offset_alinhamento(alinhamento: str, caixa_largura: float, largura_usada: float) -> float:
    """Deslocamento horizontal do bloco de colunas dentro da caixa,
    conforme o alinhamento escolhido pelo usuario (igual Word: esquerda/
    centro/direita) - "esquerda" nao desloca nada (comportamento
    historico, bloco cola na parede esquerda); "direita" desloca o bloco
    inteiro pra colar na parede direita; "centro" divide o espaco sobrando
    igualmente dos dois lados.
    """
    espaco_sobrando = max(0.0, caixa_largura - largura_usada)
    if alinhamento == "direita":
        return espaco_sobrando
    if alinhamento == "centro":
        return espaco_sobrando / 2
    return 0.0


def _largura_total_colunas(larguras: list[float]) -> float:
    """Soma das larguras das colunas + o espaco extra ENTRE elas (ver
    _ESPACO_ENTRE_COLUNAS_PONTOS) - n colunas tem (n-1) "gaps" entre si."""
    return sum(larguras) + _ESPACO_ENTRE_COLUNAS_PONTOS * max(0, len(larguras) - 1)


def _testar_encaixe(
    partes: list[tuple[str, str]], caixa_largura: float, caixa_altura: float, tamanho_fonte: float
) -> tuple[list[list[int]], list[float], bool]:
    """Para um tamanho de fonte candidato: quantas linhas cabem por
    coluna (altura), como os campos se agrupam em colunas dado isso, a
    largura que cada coluna precisa (a do campo mais largo dela) - e se
    a soma das colunas (+ o espaco entre elas) cabe na largura da caixa.
    Usado por `_organizar_em_colunas` pra buscar o maior tamanho que
    ainda cabe.
    """
    altura_linha = tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS
    linhas_por_coluna = max(1, int(caixa_altura // altura_linha))
    colunas = _agrupar_em_colunas(len(partes), linhas_por_coluna)
    larguras = [
        max(_largura_necessaria(*partes[indice], tamanho_fonte) for indice in coluna) for coluna in colunas
    ]
    return colunas, larguras, _largura_total_colunas(larguras) <= caixa_largura


def _organizar_em_colunas(
    partes: list[tuple[str, str]], caixa_largura: float, caixa_altura: float, alinhamento: str
) -> tuple[float, list["fitz.Rect"], float, float]:
    """Decide o tamanho de fonte (uniforme, pra manter a cara de carimbo)
    e a posicao de cada campo, preenchendo colunas de cima pra baixo e
    abrindo uma nova coluna a direita quando a altura da caixa acaba -
    igual texto fluindo em colunas.

    O tamanho de fonte e o MAIOR que ainda cabe (largura E altura),
    achado por busca binaria em cima de `_testar_encaixe` - nao mais um
    "chute" geometrico inicial (baseado so no formato da caixa, ignorando
    o texto real dos campos) que so ENCOLHIA a partir dali: esse chute
    costumava ficar bem menor do que realmente cabia, deixando espaco
    vazio sobrando toda vez que o usuario diminuia a caixa na interface
    (pra caixa nao cobrir alguma parte do desenho original).

    Se mesmo assim sobrar altura no tamanho encontrado, ela fica em
    branco embaixo, ancorada no canto superior esquerdo (compacto, tipo
    espacamento simples do Word), em vez de esticar as linhas pra
    preencher a caixa toda - isso continua igual.

    Retorna tambem quanto espaco em branco sobrou a esquerda/direita do
    bloco de colunas (apos aplicar o alinhamento) - usado por
    `_desenhar_rodape_data_gravacao` pra decidir se cabe por dentro da
    caixa.
    """
    tamanho_fonte = _TAMANHO_FONTE_MINIMO
    colunas_de_indices, larguras_colunas, _ = _testar_encaixe(partes, caixa_largura, caixa_altura, tamanho_fonte)

    # A altura da caixa e um teto seguro pro maior tamanho de fonte
    # plausivel (uma fonte maior que a caixa inteira nunca vai caber) -
    # nao precisa ser justo, so limitar a busca. `_MAX_TENTATIVAS_ENCAIXE`
    # bisseccoes ja convergem numa precisao muito maior do que o olho
    # humano percebe.
    baixo, alto = _TAMANHO_FONTE_MINIMO, max(caixa_altura, _TAMANHO_FONTE_MINIMO)
    for _ in range(_MAX_TENTATIVAS_ENCAIXE):
        meio = (baixo + alto) / 2
        colunas_teste, larguras_teste, cabe = _testar_encaixe(partes, caixa_largura, caixa_altura, meio)
        if cabe:
            tamanho_fonte, colunas_de_indices, larguras_colunas = meio, colunas_teste, larguras_teste
            baixo = meio
        else:
            alto = meio

    altura_linha = tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS
    largura_usada = _largura_total_colunas(larguras_colunas)
    offset_x = _offset_alinhamento(alinhamento, caixa_largura, largura_usada)

    retangulos: list["fitz.Rect | None"] = [None] * len(partes)
    x = offset_x
    for coluna, largura_coluna in zip(colunas_de_indices, larguras_colunas):
        for linha, indice in enumerate(coluna):
            y = linha * altura_linha
            retangulos[indice] = fitz.Rect(x, y, x + largura_coluna, y + altura_linha)
        x += largura_coluna + _ESPACO_ENTRE_COLUNAS_PONTOS

    espaco_esquerda = offset_x
    espaco_direita = max(0.0, caixa_largura - offset_x - largura_usada)
    return tamanho_fonte, retangulos, espaco_esquerda, espaco_direita


def _inserir_texto_simples(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    area_texto: "fitz.Rect",
    area_texto_pagina: "fitz.Rect",
    texto: str,
    tamanho_fonte: float,
    rotacao_texto: int,
    morph: "tuple[fitz.Point, fitz.Matrix] | None",
    alinhamento_texto: int,
) -> None:
    """Campo sem valor (so o rotulo, ex: "CLIENTE" quando nao ha
    cliente) - desenhado inteiro no tamanho normal, sem a divisao
    rotulo-pequeno/valor-grande de _desenhar_rotulo_e_valor (nao faz
    sentido encolher um rotulo que e a UNICA informacao do campo).

    Testa antes com `_cabe_em_uma_linha` (nao so a estimativa de
    get_text_length, que pode divergir bastante do que o insert_textbox
    de verdade precisa quando o texto tem acento) e so desenha (no Shape
    de verdade) DEPOIS de achar um tamanho confirmado - mesmo motivo de
    _desenhar_campo separar medir/testar de desenhar: uma tentativa
    fracassada dentro do Shape de verdade fica na fila ate o commit()
    final tambem.
    """
    while tamanho_fonte > _TAMANHO_FONTE_MINIMO and not _cabe_em_uma_linha(
        pagina, texto, tamanho_fonte, area_texto.width, area_texto.height
    ):
        tamanho_fonte = max(tamanho_fonte * 0.85, _TAMANHO_FONTE_MINIMO)

    shape.insert_textbox(
        area_texto_pagina,
        texto,
        fontsize=tamanho_fonte,
        fontname="helv",
        align=alinhamento_texto,
        rotate=rotacao_texto,
        morph=morph,
    )


def _cabe_em_uma_linha(pagina: "fitz.Page", texto: str, tamanho_fonte: float, largura: float, altura: float) -> bool:
    """Testa se `texto` cabe numa linha so dentro de largura x altura, no
    tamanho de fonte dado - usando o proprio insert_textbox como
    "oraculo" (mais confiavel que confiar cegamente na estimativa de
    get_text_length, que PODE DIVERGIR BASTANTE de quanto o insert_textbox
    de verdade precisa quando o texto tem caractere acentuado -
    confirmado empiricamente: p.ex. "CÓD:" pode precisar de ~40-70% A
    MAIS de largura do que get_text_length estima, dependendo do
    caractere, enquanto texto so-ASCII bate exatamente com a estimativa).

    A altura testada e limitada a UMA linha (`tamanho_fonte *
    _ESPACAMENTO_ENTRE_LINHAS`) mesmo que `altura` disponivel seja maior
    - senao o proprio insert_textbox pode "resolver" um texto largo
    demais QUEBRANDO em 2+ linhas dentro do espaco vertical sobrando, o
    que ele considera sucesso (o texto todo coube, so que quebrado) mas
    pra nos e uma FALHA: os campos do carimbo sao sempre uma linha so -
    um rotulo/valor quebrado em 2 linhas fica ilegivel e fora do lugar.

    Desenha num Shape DESCARTAVEL (nunca commitado - `shape.commit()`
    e o unico ponto que escreve de verdade no PDF; um Shape em que
    commit() nunca e chamado simplesmente nao tem efeito nenhum, vira
    lixo do Python normal) - por isso e seguro chamar isso quantas vezes
    for preciso so pra decidir o tamanho, sem arriscar deixar tentativas
    fracassadas visiveis no resultado final (ver o comentario em
    _desenhar_campo sobre esse bug ja corrigido uma vez).
    """
    altura_uma_linha = min(altura, tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS)
    shape_descartavel = pagina.new_shape()
    rect = fitz.Rect(0, 0, largura, altura_uma_linha)
    coube = shape_descartavel.insert_textbox(
        rect, texto, fontsize=tamanho_fonte, fontname="helv", align=fitz.TEXT_ALIGN_LEFT
    )
    return coube >= 0


_TENTATIVAS_BUSCA_LARGURA_TEXTO = 20


def _largura_real_necessaria(pagina: "fitz.Page", texto: str, tamanho_fonte: float, altura_disponivel: float) -> float:
    """Busca binaria pela MENOR largura em que `texto` realmente cabe
    numa linha so, no tamanho de fonte dado - usando `_cabe_em_uma_linha`
    (insert_textbox de verdade) como juiz, em vez de confiar na
    estimativa de get_text_length com uma folga fixa.

    Por que nao da pra so aumentar a folga de get_text_length e seguir
    encolhendo a fonte quando nao couber (jeito mais simples, tentado
    primeiro): a divergencia entre get_text_length e o que insert_textbox
    precisa de verdade para texto acentuado (ver _cabe_em_uma_linha) e
    proporcional ao tamanho da fonte (confirmado empiricamente: pra
    "CÓD:", sempre ~72% a mais de largura do que get_text_length estima,
    em QUALQUER tamanho de fonte testado, de 6pt a 28pt) - entao encolher
    a fonte nao resolve, o "buraco" na estimativa encolhe na mesma
    proporcao e nunca fecha. So medir de verdade (nao estimar) elimina
    esse problema estruturalmente, pra qualquer caractere/fonte.
    """
    baixo = fitz.get_text_length(texto, fontname="helv", fontsize=tamanho_fonte)
    alto = baixo * 1.5 + 4
    while not _cabe_em_uma_linha(pagina, texto, tamanho_fonte, alto, altura_disponivel):
        alto = alto * 1.5 + 4

    for _ in range(_TENTATIVAS_BUSCA_LARGURA_TEXTO):
        meio = (baixo + alto) / 2
        if _cabe_em_uma_linha(pagina, texto, tamanho_fonte, meio, altura_disponivel):
            alto = meio
        else:
            baixo = meio

    return alto + 0.5  # pequena folga extra pra nao ficar exatamente no limite


def _medir_rotulo_e_valor(
    pagina: "fitz.Page", texto_rotulo: str, valor: str, tamanho_valor: float, altura_disponivel: float
) -> tuple[float, float, float]:
    """(tamanho_rotulo, largura_rotulo, largura_valor) pra um tamanho_valor
    candidato - larguras JA VERIFICADAS via `_largura_real_necessaria`
    (nao estimadas), entao o chamador so precisa comparar a SOMA contra
    a largura da celula pra decidir se cabe. So MEDE, nao desenha nada -
    ver _desenhar_campo pro motivo.
    """
    tamanho_rotulo = tamanho_valor * _FRACAO_FONTE_ROTULO
    # O rotulo (fonte menor) e desenhado deslocado pra baixo pra alinhar
    # a linha de base com o valor (ver _desenhar_rotulo_e_valor) - por
    # isso tem MENOS altura disponivel de verdade do que a linha inteira.
    altura_rotulo = altura_disponivel - _ASCENDER_HELV * (tamanho_valor - tamanho_rotulo)
    largura_rotulo = _largura_real_necessaria(pagina, texto_rotulo, tamanho_rotulo, altura_rotulo)
    largura_valor = _largura_real_necessaria(pagina, valor, tamanho_valor, altura_disponivel)
    return tamanho_rotulo, largura_rotulo, largura_valor


def _desenhar_rotulo_e_valor(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    area_texto: "fitz.Rect",
    texto_rotulo: str,
    valor: str,
    tamanho_rotulo: float,
    tamanho_valor: float,
    largura_rotulo: float,
    largura_valor: float,
    rotacao_texto: int,
    morph: "tuple[fitz.Point, fitz.Matrix] | None",
    alinhamento_texto: int,
) -> None:
    """Desenha "ROTULO: " (fonte menor) seguido de `valor` (fonte maior,
    a informacao que realmente importa) lado a lado NA MESMA LINHA DE
    BASE - dois `insert_textbox` (um pra cada tamanho) em vez de um so,
    ja que PyMuPDF nao mistura tamanhos de fonte numa unica chamada.
    Recebe os tamanhos/larguras JA DECIDIDOS por `_desenhar_campo` (via
    _medir_rotulo_e_valor) - so desenha, nao decide nem tenta de novo (ver
    o comentario em _desenhar_campo sobre por que decidir e desenhar
    foram propositalmente separados).

    Linha de base alinhada via `_ASCENDER_HELV`: ambos os textos sao
    top-aligned dentro do proprio retangulo (comportamento padrao do
    insert_textbox), e o retangulo do rotulo (fonte menor) e deslocado
    pra baixo o suficiente pra sua linha de base coincidir com a do
    valor (fonte maior) - senao o rotulo pequeno flutuaria mais alto que
    o valor, em vez de "sentado" na mesma linha.
    """
    largura_total = largura_rotulo + largura_valor
    # Mesmo mecanismo de _offset_alinhamento, mas posicionando o bloco
    # rotulo+valor DENTRO da propria celula (que pode ser mais larga que
    # o texto, ver _organizar_em_colunas) - "esquerda" cola na parede
    # esquerda da celula, "direita" na direita, "centro" divide a folga.
    folga = max(0.0, area_texto.width - largura_total)
    if alinhamento_texto == fitz.TEXT_ALIGN_RIGHT:
        offset = folga
    elif alinhamento_texto == fitz.TEXT_ALIGN_CENTER:
        offset = folga / 2
    else:
        offset = 0.0

    baseline_y = area_texto.y0 + tamanho_valor * _ASCENDER_HELV
    y0_rotulo = baseline_y - tamanho_rotulo * _ASCENDER_HELV

    x0 = area_texto.x0 + offset
    rect_rotulo = fitz.Rect(x0, y0_rotulo, x0 + largura_rotulo, area_texto.y1)
    rect_valor = fitz.Rect(x0 + largura_rotulo, area_texto.y0, x0 + largura_total, area_texto.y1)

    shape.insert_textbox(
        rect_rotulo * pagina.derotation_matrix,
        texto_rotulo,
        fontsize=tamanho_rotulo,
        fontname="helv",
        rotate=rotacao_texto,
        morph=morph,
        align=fitz.TEXT_ALIGN_LEFT,
    )
    shape.insert_textbox(
        rect_valor * pagina.derotation_matrix,
        valor,
        fontsize=tamanho_valor,
        fontname="helv",
        rotate=rotacao_texto,
        morph=morph,
        align=fitz.TEXT_ALIGN_LEFT,
    )


def _desenhar_campo(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    rotulo: str,
    valor: str,
    campo_rect: "fitz.Rect",
    tamanho_fonte: float,
    morph: "tuple[fitz.Point, fitz.Matrix] | None",
    alinhamento_texto: int,
) -> None:
    # Margem so na horizontal (separa campos vizinhos e afasta da borda
    # da caixa). Na vertical a altura da linha ja e calculada exatamente
    # pro tamanho da fonte (_ESPACAMENTO_ENTRE_LINHAS) - tirar margem
    # dela de novo deixava menos altura do que o insert_textbox precisa
    # pra caber uma linha so, e nada era desenhado.
    margem = _MARGEM_INTERNA_PONTOS
    area_texto = fitz.Rect(
        campo_rect.x0 + margem,
        campo_rect.y0,
        campo_rect.x1 - margem,
        campo_rect.y1,
    )
    # Rect calculado no sistema "visual" (page.rect) - convertido pro cru
    # da pagina antes de desenhar (ver comentario em gravar_carimbo).
    # rotate= contrarrota o texto em si, senao ele fica de lado/de cabeca
    # pra baixo quando a pagina tem /Rotate aplicado no visualizador.
    rotacao_texto = pagina.rotation

    if not valor:
        _inserir_texto_simples(
            shape, pagina, area_texto, area_texto * pagina.derotation_matrix, rotulo, tamanho_fonte, rotacao_texto, morph, alinhamento_texto
        )
        return

    # `alinhamento_texto` posiciona o bloco rotulo+valor DENTRO da propria
    # celula (que tem a largura do campo mais largo da coluna - ver
    # _organizar_em_colunas): com "esquerda" cola na parede esquerda da
    # celula (igual paragrafo no Word); com "centro"/"direita", cada
    # LINHA se alinha pela SUA propria largura de texto dentro da celula
    # - e por isso linhas mais curtas acompanham as mais longas, em vez
    # de todas ficarem coladas a esquerda so porque o bloco inteiro foi
    # deslocado (ver _offset_alinhamento, que desloca o bloco - os dois
    # mecanismos juntos que fazem o alinhamento funcionar de verdade).
    #
    # Decide o tamanho SO MEDINDO (_medir_rotulo_e_valor, que ja VERIFICA
    # de verdade que rotulo e valor cabem cada um numa linha - nao so
    # estima - antes de devolver uma largura, sem desenhar nada no PDF de
    # verdade) e encolhe nesse loop ate a SOMA caber na celula - so entao
    # desenha, UMA UNICA VEZ. Bug ja corrigido uma vez: desenhar
    # (insert_textbox no Shape de verdade) a cada tentativa do loop de
    # encolhimento deixava tentativas fracassadas na fila do Shape ate o
    # commit() final tambem, entao ficavam visiveis, empilhadas/coladas
    # na tentativa que deu certo - medir e desenhar precisam ficar
    # separados por isso.
    texto_rotulo = f"{rotulo}: "
    tamanho_valor = tamanho_fonte
    tamanho_rotulo, largura_rotulo, largura_valor = _medir_rotulo_e_valor(
        pagina, texto_rotulo, valor, tamanho_valor, area_texto.height
    )
    while tamanho_valor > _TAMANHO_FONTE_MINIMO and (largura_rotulo + largura_valor) > area_texto.width:
        tamanho_valor = max(tamanho_valor * 0.85, _TAMANHO_FONTE_MINIMO)
        tamanho_rotulo, largura_rotulo, largura_valor = _medir_rotulo_e_valor(
            pagina, texto_rotulo, valor, tamanho_valor, area_texto.height
        )

    _desenhar_rotulo_e_valor(
        shape, pagina, area_texto, texto_rotulo, valor,
        tamanho_rotulo, tamanho_valor, largura_rotulo, largura_valor,
        rotacao_texto, morph, alinhamento_texto,
    )


# As 13 posicoes possiveis do rodape "Impresso em", na ordem que os
# botoes "Anterior"/"Proximo" do frontend navegam (ver ViewerPage.tsx) -
# "automatico" + esquerda/direita (parede inteira, texto vertical) x
# dentro/fora + os 4 CANTOS (texto horizontal, encostado num canto
# especifico) x dentro/fora. Em vez de um botao por posicao (13
# botoes), o usuario vai clicando ate achar o lugar certo.
POSICOES_RODAPE = (
    "automatico",
    "esquerda_dentro", "esquerda_fora",
    "direita_dentro", "direita_fora",
    "cima_esquerda_dentro", "cima_esquerda_fora",
    "cima_direita_dentro", "cima_direita_fora",
    "baixo_esquerda_dentro", "baixo_esquerda_fora",
    "baixo_direita_dentro", "baixo_direita_fora",
)


def _lado_e_dentro(posicao_rodape: str) -> tuple[str, bool]:
    """Separa "posicao_rodape" (ex: "cima_direita_fora") em lado (ex:
    "cima_direita") e dentro/fora (bool) - so a ULTIMA palavra decide
    dentro/fora, o resto e o lado (que pode ter 1 ou 2 palavras: "esquerda"
    vs "cima_direita")."""
    lado, _, dentro_str = posicao_rodape.rpartition("_")
    return lado, dentro_str == "dentro"


def _retangulo_rodape(
    caixa_x0: float, caixa_y0: float, caixa_largura: float, caixa_altura: float, lado: str, dentro: bool
) -> tuple["fitz.Rect", bool, int]:
    """Retangulo (sistema visual, pre-derotation) onde desenhar a legenda
    pro lado escolhido, dentro ou fora da caixa - se o texto deve ser
    vertical (esquerda/direita, parede inteira, texto de baixo pra cima)
    ou horizontal (cantos, igual o resto do carimbo) - e o alinhamento do
    texto dentro do retangulo.

    Esquerda/direita reservam uma faixa fina que percorre toda a ALTURA
    da caixa. Os 4 cantos (cima_esquerda/cima_direita/baixo_esquerda/
    baixo_direita) reservam uma faixa fina que percorre toda a LARGURA
    (igual esquerda/direita, so que no eixo horizontal) - mas alinhando
    o texto pra ESQUERDA ou DIREITA dentro dela, pra ele ficar colado
    num canto especifico em vez de sempre no inicio da parede.
    """
    if lado == "esquerda":
        x0 = (
            caixa_x0 + _ESPACO_RODAPE_BORDA_PONTOS
            if dentro
            else caixa_x0 - _ESPACO_RODAPE_BORDA_PONTOS - _ALTURA_RODAPE_PONTOS
        )
        return fitz.Rect(x0, caixa_y0, x0 + _ALTURA_RODAPE_PONTOS, caixa_y0 + caixa_altura), True, fitz.TEXT_ALIGN_LEFT

    if lado == "direita":
        x0 = (
            caixa_x0 + caixa_largura - _ALTURA_RODAPE_PONTOS - _ESPACO_RODAPE_BORDA_PONTOS
            if dentro
            else caixa_x0 + caixa_largura + _ESPACO_RODAPE_BORDA_PONTOS
        )
        return fitz.Rect(x0, caixa_y0, x0 + _ALTURA_RODAPE_PONTOS, caixa_y0 + caixa_altura), True, fitz.TEXT_ALIGN_LEFT

    # Os 4 cantos: "cima_esquerda" | "cima_direita" | "baixo_esquerda" | "baixo_direita".
    no_topo = lado.startswith("cima")
    align = fitz.TEXT_ALIGN_RIGHT if lado.endswith("direita") else fitz.TEXT_ALIGN_LEFT
    if no_topo:
        y0 = (
            caixa_y0 + _ESPACO_RODAPE_BORDA_PONTOS
            if dentro
            else caixa_y0 - _ESPACO_RODAPE_BORDA_PONTOS - _ALTURA_RODAPE_PONTOS
        )
    else:
        y0 = (
            caixa_y0 + caixa_altura - _ALTURA_RODAPE_PONTOS - _ESPACO_RODAPE_BORDA_PONTOS
            if dentro
            else caixa_y0 + caixa_altura + _ESPACO_RODAPE_BORDA_PONTOS
        )
    return fitz.Rect(caixa_x0, y0, caixa_x0 + caixa_largura, y0 + _ALTURA_RODAPE_PONTOS), False, align


def _desenhar_rodape_data_gravacao(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    caixa_x0: float,
    caixa_y0: float,
    caixa_largura: float,
    caixa_altura: float,
    morph: "tuple[fitz.Point, fitz.Matrix] | None",
    alinhamento: str,
    espaco_esquerda: float,
    espaco_direita: float,
    posicao_rodape: str,
) -> None:
    """Legenda minuscula com a data/hora em que o carimbo foi gravado -
    fica visivel na impressao para auditoria de quando o desenho foi
    alterado pela ultima vez, sem entrar na contagem de campos/layout do
    carimbo em si (tamanho fixo, nao escala com a caixa).

    `posicao_rodape` escolhe onde (ver POSICOES_RODAPE): "automatico"
    mantem o comportamento historico - parede OPOSTA ao alinhamento do
    conteudo (normalmente e ali que sobra espaco em branco), por dentro
    da caixa se couber, senao por fora, sempre vertical (baixo pra cima,
    "Girar Texto para Cima" do Excel). Qualquer outra posicao (ex:
    "cima_direita_fora") e desenhada exatamente ali, sem checar se sobra
    espaco - o usuario ve o resultado na previa e decide (ver "Anterior"/
    "Proximo" no ViewerPage.tsx).
    """
    # Ano abreviado (%y), mesma convencao de _formatar_entrega em
    # desenhos.py - regra unica pra qualquer data que aparece no carimbo.
    agora = datetime.now().strftime("%d/%m/%y %H:%M")
    texto = f"Impresso em {agora}"

    if posicao_rodape in POSICOES_RODAPE and posicao_rodape != "automatico":
        lado, dentro = _lado_e_dentro(posicao_rodape)
    else:
        lado = "esquerda" if alinhamento == "direita" else "direita"
        espaco_disponivel = espaco_esquerda if lado == "esquerda" else espaco_direita
        dentro = espaco_disponivel >= (_ALTURA_RODAPE_PONTOS + _FOLGA_MINIMA_RODAPE_PONTOS)

    rect_visual, vertical, alinhamento_texto = _retangulo_rodape(
        caixa_x0, caixa_y0, caixa_largura, caixa_altura, lado, dentro
    )
    rect_pagina = rect_visual * pagina.derotation_matrix
    rotacao_texto = (90 + pagina.rotation) % 360 if vertical else pagina.rotation

    shape.insert_textbox(
        rect_pagina,
        texto,
        fontsize=_TAMANHO_FONTE_RODAPE,
        fontname="helv",
        color=(0, 0, 0),
        rotate=rotacao_texto,
        align=alinhamento_texto,
        morph=morph,
    )
