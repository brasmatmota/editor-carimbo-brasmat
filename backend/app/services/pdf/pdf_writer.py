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
_TAMANHO_FONTE_RODAPE = 5.0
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

        textos = [_texto_do_campo(campo, valores) for campo in template.campos]
        alinhamento = posicao.get("alinhamento") or "esquerda"
        tamanho_fonte, retangulos_locais, espaco_esquerda, espaco_direita = _organizar_em_colunas(
            textos, caixa_largura, caixa_altura, alinhamento
        )
        alinhamento_texto = _ALINHAMENTO_TEXTO.get(alinhamento, fitz.TEXT_ALIGN_LEFT)

        for texto, retangulo_local in zip(textos, retangulos_locais):
            campo_rect = retangulo_local + (caixa_x0, caixa_y0, caixa_x0, caixa_y0)
            _desenhar_campo(shape, pagina, texto, campo_rect, tamanho_fonte, morph, alinhamento_texto)

        _desenhar_rodape_data_gravacao(
            shape, pagina, caixa_x0, caixa_y0, caixa_largura, caixa_altura, morph,
            alinhamento, espaco_esquerda, espaco_direita,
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


def _texto_do_campo(campo, valores: dict[str, str]) -> str:
    valor = valores.get(campo.chave, "")
    return f"{campo.rotulo}: {valor}" if valor else campo.rotulo


def _largura_necessaria(texto: str, tamanho_fonte: float) -> float:
    # Margem de seguranca (10%): a quebra de linha do proprio insert_textbox
    # pode divergir por uma fracao de ponto da estimativa de
    # get_text_length - sem essa folga, um campo justo demais quebra no
    # meio da palavra em vez de so encolher.
    largura_texto = fitz.get_text_length(texto, fontname="helv", fontsize=tamanho_fonte) / 0.9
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


def _testar_encaixe(
    textos: list[str], caixa_largura: float, caixa_altura: float, tamanho_fonte: float
) -> tuple[list[list[int]], list[float], bool]:
    """Para um tamanho de fonte candidato: quantas linhas cabem por
    coluna (altura), como os campos se agrupam em colunas dado isso, a
    largura que cada coluna precisa (a do campo mais largo dela) - e se
    a soma das colunas cabe na largura da caixa. Usado por
    `_organizar_em_colunas` pra buscar o maior tamanho que ainda cabe.
    """
    altura_linha = tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS
    linhas_por_coluna = max(1, int(caixa_altura // altura_linha))
    colunas = _agrupar_em_colunas(len(textos), linhas_por_coluna)
    larguras = [
        max(_largura_necessaria(textos[indice], tamanho_fonte) for indice in coluna) for coluna in colunas
    ]
    return colunas, larguras, sum(larguras) <= caixa_largura


def _organizar_em_colunas(
    textos: list[str], caixa_largura: float, caixa_altura: float, alinhamento: str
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
    colunas_de_indices, larguras_colunas, _ = _testar_encaixe(textos, caixa_largura, caixa_altura, tamanho_fonte)

    # A altura da caixa e um teto seguro pro maior tamanho de fonte
    # plausivel (uma fonte maior que a caixa inteira nunca vai caber) -
    # nao precisa ser justo, so limitar a busca. `_MAX_TENTATIVAS_ENCAIXE`
    # bisseccoes ja convergem numa precisao muito maior do que o olho
    # humano percebe.
    baixo, alto = _TAMANHO_FONTE_MINIMO, max(caixa_altura, _TAMANHO_FONTE_MINIMO)
    for _ in range(_MAX_TENTATIVAS_ENCAIXE):
        meio = (baixo + alto) / 2
        colunas_teste, larguras_teste, cabe = _testar_encaixe(textos, caixa_largura, caixa_altura, meio)
        if cabe:
            tamanho_fonte, colunas_de_indices, larguras_colunas = meio, colunas_teste, larguras_teste
            baixo = meio
        else:
            alto = meio

    altura_linha = tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS
    largura_usada = sum(larguras_colunas)
    offset_x = _offset_alinhamento(alinhamento, caixa_largura, largura_usada)

    retangulos: list["fitz.Rect | None"] = [None] * len(textos)
    x = offset_x
    for coluna, largura_coluna in zip(colunas_de_indices, larguras_colunas):
        for linha, indice in enumerate(coluna):
            y = linha * altura_linha
            retangulos[indice] = fitz.Rect(x, y, x + largura_coluna, y + altura_linha)
        x += largura_coluna

    espaco_esquerda = offset_x
    espaco_direita = max(0.0, caixa_largura - offset_x - largura_usada)
    return tamanho_fonte, retangulos, espaco_esquerda, espaco_direita


def _desenhar_campo(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    texto: str,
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
    area_texto_pagina = area_texto * pagina.derotation_matrix
    rotacao_texto = pagina.rotation

    # `align` posiciona o texto DENTRO da propria celula (que tem a
    # largura do campo mais largo da coluna - ver _organizar_em_colunas):
    # com "esquerda" cada linha cola na parede esquerda da celula (igual
    # paragrafo no Word); com "centro"/"direita", cada linha se alinha
    # pela SUA propria largura de texto dentro da celula - e por isso
    # linhas mais curtas acompanham as mais longas, em vez de todas
    # ficarem coladas a esquerda so porque o bloco inteiro foi deslocado
    # (ver _offset_alinhamento, que desloca o bloco - os dois mecanismos
    # juntos que fazem o alinhamento funcionar de verdade). Nao encolhe
    # sozinho: se o texto nao couber (largura OU altura), nao desenha
    # nada e devolve um numero negativo (o quanto faltou de espaco) -
    # sem lançar erro. O tamanho da fonte ja foi calculado pra caber
    # (_organizar_em_colunas mede a largura real de cada campo antes de
    # posiciona-lo), mas mantem esse ultimo fallback por seguranca (ex:
    # acentuacao com metrica um pouco diferente do estimado).
    while tamanho_fonte > _TAMANHO_FONTE_MINIMO:
        coube = shape.insert_textbox(
            area_texto_pagina,
            texto,
            fontsize=tamanho_fonte,
            fontname="helv",
            rotate=rotacao_texto,
            morph=morph,
            align=alinhamento_texto,
        )
        if coube >= 0:
            return
        tamanho_fonte *= 0.85

    shape.insert_textbox(
        area_texto_pagina,
        texto,
        fontsize=_TAMANHO_FONTE_MINIMO,
        fontname="helv",
        align=alinhamento_texto,
        rotate=rotacao_texto,
        morph=morph,
    )


def _lado_rodape(alinhamento: str) -> str:
    """A legenda sempre fica na parede OPOSTA ao alinhamento do conteudo
    - e ali que normalmente sobra espaco em branco pra ela ocupar (ver
    _desenhar_rodape_data_gravacao). "centro" nao tem um lado obviamente
    "oposto" (o espaco sobra dos dois lados igualmente) - a direita fica
    como padrao razoavel, igual o comportamento historico (antes de
    existir alinhamento) sempre desenhava a legenda a direita.
    """
    return "esquerda" if alinhamento == "direita" else "direita"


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
) -> None:
    """Legenda minuscula com a data/hora em que o carimbo foi gravado,
    texto vertical de baixo para cima (equivalente ao "Girar Texto para
    Cima" do Excel) - fica visivel na impressao para auditoria de quando
    o desenho foi alterado pela ultima vez, sem entrar na contagem de
    campos/layout do carimbo em si (tamanho fixo, nao escala com a
    caixa).

    Desenhada por DENTRO da borda tracejada, na parede oposta ao
    alinhamento do conteudo (ver _lado_rodape) - normalmente e ali que
    sobra espaco em branco (ver captura de tela que motivou isso: caixas
    largas com poucos campos deixavam metade da caixa vazia). Só cai pra
    fora da caixa (comportamento antigo, a direita) se nem por dentro
    nem por fora daquele lado houver espaco - o que so acontece se os
    campos ocuparem a caixa quase inteira.
    """
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    texto = f"Impresso em {agora}"

    lado = _lado_rodape(alinhamento)
    espaco_disponivel = espaco_esquerda if lado == "esquerda" else espaco_direita
    espaco_necessario = _ALTURA_RODAPE_PONTOS + _FOLGA_MINIMA_RODAPE_PONTOS

    if espaco_disponivel >= espaco_necessario:
        # Cabe por dentro da caixa, colada na parede correspondente.
        x0 = (
            caixa_x0 + _ESPACO_RODAPE_BORDA_PONTOS
            if lado == "esquerda"
            else caixa_x0 + caixa_largura - _ALTURA_RODAPE_PONTOS - _ESPACO_RODAPE_BORDA_PONTOS
        )
    else:
        # Sem espaco por dentro: cai pra fora da caixa, do mesmo lado.
        x0 = (
            caixa_x0 - _ESPACO_RODAPE_BORDA_PONTOS - _ALTURA_RODAPE_PONTOS
            if lado == "esquerda"
            else caixa_x0 + caixa_largura + _ESPACO_RODAPE_BORDA_PONTOS
        )

    rect_visual = fitz.Rect(x0, caixa_y0, x0 + _ALTURA_RODAPE_PONTOS, caixa_y0 + caixa_altura)
    rect_pagina = rect_visual * pagina.derotation_matrix

    shape.insert_textbox(
        rect_pagina,
        texto,
        fontsize=_TAMANHO_FONTE_RODAPE,
        fontname="helv",
        color=(0, 0, 0),
        rotate=(90 + pagina.rotation) % 360,
        morph=morph,
    )
