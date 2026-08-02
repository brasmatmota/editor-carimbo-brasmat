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

import fitz

from app.stamp.layout import estimar_linhas
from app.stamp.schema import TemplateCarimbo

_MARGEM_INTERNA_PONTOS = 1.5
_TAMANHO_FONTE_MINIMO = 4.0
_BORDA_TRACEJADA = "[3 3] 0"
_FRACAO_ALTURA_LINHA_PADRAO = 0.6
# insert_textbox precisa de ~1.67x o tamanho da fonte de altura pra
# caber uma linha (medido empiricamente com fitz - bem mais que o
# "espacamento simples" ingenuo de 1.2x) - 1.75x da uma folga pequena
# de seguranca em cima disso.
_ESPACAMENTO_ENTRE_LINHAS = 1.75
_FATOR_ENCOLHER_FONTE = 0.92
_TAMANHO_FONTE_RODAPE = 5.0
_ESPACO_RODAPE_BORDA_PONTOS = 1.5
_ALTURA_RODAPE_PONTOS = _TAMANHO_FONTE_RODAPE * _ESPACAMENTO_ENTRE_LINHAS
_MAX_TENTATIVAS_ENCAIXE = 60


def gravar_carimbo(
    conteudo_pdf_entrada: bytes,
    template: TemplateCarimbo,
    valores: dict[str, str],
    posicao: dict[str, float],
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

        shape.draw_rect(
            fitz.Rect(caixa_x0, caixa_y0, caixa_x0 + caixa_largura, caixa_y0 + caixa_altura)
            * pagina.derotation_matrix
        )
        shape.finish(color=(0, 0, 0), width=1, dashes=_BORDA_TRACEJADA, morph=morph)

        textos = [_texto_do_campo(campo, valores) for campo in template.campos]
        fracao_fonte = min(
            (campo.tamanho_fonte_relativo for campo in template.campos), default=_FRACAO_ALTURA_LINHA_PADRAO
        )
        tamanho_fonte, retangulos_locais = _organizar_em_colunas(textos, caixa_largura, caixa_altura, fracao_fonte)

        for texto, retangulo_local in zip(textos, retangulos_locais):
            campo_rect = retangulo_local + (caixa_x0, caixa_y0, caixa_x0, caixa_y0)
            _desenhar_campo(shape, pagina, texto, campo_rect, tamanho_fonte, morph)

        _desenhar_rodape_data_gravacao(shape, pagina, caixa_x0, caixa_y0, caixa_largura, caixa_altura, morph)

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


def _organizar_em_colunas(
    textos: list[str], caixa_largura: float, caixa_altura: float, fracao_fonte: float
) -> tuple[float, list["fitz.Rect"]]:
    """Decide o tamanho de fonte (uniforme, pra manter a cara de carimbo)
    e a posicao de cada campo, preenchendo colunas de cima pra baixo e
    abrindo uma nova coluna a direita quando a altura da caixa acaba -
    igual texto fluindo em colunas. A altura de cada linha e compacta
    (proporcional a propria fonte, tipo espacamento simples do Word),
    entao a fonte tenta crescer ate ocupar a largura disponivel sem
    esticar as linhas pra preencher a caixa toda - se sobrar altura, ela
    fica em branco embaixo, ancorada no canto superior esquerdo, em vez
    de virar espaco extra entre as linhas.
    """
    tamanho_fonte = max(
        caixa_altura / max(1, estimar_linhas(len(textos), caixa_largura, caixa_altura)) * fracao_fonte,
        _TAMANHO_FONTE_MINIMO,
    )

    colunas_de_indices: list[list[int]] = []
    larguras_colunas: list[float] = []
    altura_linha = tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS

    for _ in range(_MAX_TENTATIVAS_ENCAIXE):
        altura_linha = tamanho_fonte * _ESPACAMENTO_ENTRE_LINHAS
        linhas_por_coluna = max(1, int(caixa_altura // altura_linha))

        colunas_de_indices = _agrupar_em_colunas(len(textos), linhas_por_coluna)
        larguras_colunas = [
            max(_largura_necessaria(textos[indice], tamanho_fonte) for indice in coluna)
            for coluna in colunas_de_indices
        ]

        if sum(larguras_colunas) <= caixa_largura or tamanho_fonte <= _TAMANHO_FONTE_MINIMO:
            break
        tamanho_fonte = max(tamanho_fonte * _FATOR_ENCOLHER_FONTE, _TAMANHO_FONTE_MINIMO)

    retangulos: list["fitz.Rect | None"] = [None] * len(textos)
    x = 0.0
    for coluna, largura_coluna in zip(colunas_de_indices, larguras_colunas):
        for linha, indice in enumerate(coluna):
            y = linha * altura_linha
            retangulos[indice] = fitz.Rect(x, y, x + largura_coluna, y + altura_linha)
        x += largura_coluna

    return tamanho_fonte, retangulos


def _desenhar_campo(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    texto: str,
    campo_rect: "fitz.Rect",
    tamanho_fonte: float,
    morph: "tuple[fitz.Point, fitz.Matrix] | None",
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

    # insert_textbox alinha a esquerda e no topo por padrao - e o que
    # queremos (referencia no canto superior esquerdo da celula, como
    # paragrafo no Word). Nao encolhe sozinho: se o texto nao couber
    # (largura OU altura), nao desenha nada e devolve um numero negativo
    # (o quanto faltou de espaco) - sem lançar erro. O tamanho da fonte
    # ja foi calculado pra caber (_organizar_em_colunas mede a largura
    # real de cada campo antes de posiciona-lo), mas mantem esse ultimo
    # fallback por seguranca (ex: acentuacao com metrica um pouco
    # diferente do estimado).
    while tamanho_fonte > _TAMANHO_FONTE_MINIMO:
        coube = shape.insert_textbox(
            area_texto_pagina,
            texto,
            fontsize=tamanho_fonte,
            fontname="helv",
            rotate=rotacao_texto,
            morph=morph,
        )
        if coube >= 0:
            return
        tamanho_fonte *= 0.85

    shape.insert_textbox(
        area_texto_pagina,
        texto,
        fontsize=_TAMANHO_FONTE_MINIMO,
        fontname="helv",
        rotate=rotacao_texto,
        morph=morph,
    )


def _desenhar_rodape_data_gravacao(
    shape: "fitz.Shape",
    pagina: "fitz.Page",
    caixa_x0: float,
    caixa_y0: float,
    caixa_largura: float,
    caixa_altura: float,
    morph: "tuple[fitz.Point, fitz.Matrix] | None",
) -> None:
    """Legenda minuscula na parede direita da caixa (fora da borda
    tracejada), texto vertical de baixo para cima (equivalente ao
    "Girar Texto para Cima" do Excel), com a data/hora em que o
    carimbo foi gravado - fica visivel na impressao para auditoria de
    quando o desenho foi alterado pela ultima vez, sem entrar na
    contagem de campos/layout do carimbo em si (tamanho fixo, nao
    escala com a caixa).
    """
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    texto = f"Impresso em {agora}"

    rect_visual = fitz.Rect(
        caixa_x0 + caixa_largura + _ESPACO_RODAPE_BORDA_PONTOS,
        caixa_y0,
        caixa_x0 + caixa_largura + _ESPACO_RODAPE_BORDA_PONTOS + _ALTURA_RODAPE_PONTOS,
        caixa_y0 + caixa_altura,
    )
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
