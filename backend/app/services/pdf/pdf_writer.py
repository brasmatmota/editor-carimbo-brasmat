"""
Gravacao do carimbo no PDF.

Responsabilidade unica: dado um TemplateCarimbo (app/stamp/schema.py)
preenchido com valores e uma posicao/tamanho confirmados pelo usuario,
desenhar o carimbo (linhas, textos, bordas) diretamente no PDF via
PyMuPDF. Este modulo NUNCA decide a posicao - apenas recebe a posicao
ja validada pelo usuario e desenha.
"""
from pathlib import Path

import fitz

from app.stamp.schema import TemplateCarimbo

_MARGEM_INTERNA_PONTOS = 2.0
_TAMANHO_FONTE_MINIMO = 4.0


def gravar_carimbo(
    caminho_pdf_entrada: Path,
    caminho_pdf_saida: Path,
    template: TemplateCarimbo,
    valores: dict[str, str],
    posicao: dict[str, float],
) -> None:
    """Desenha o carimbo preenchido no PDF e salva o resultado.

    `posicao` traz "pagina" (1-indexado) e x/y/largura/altura relativos
    (0.0-1.0) a pagina - a mesma convencao usada pela caixa editavel no
    frontend. Cada campo do template e posicionado, por sua vez, como
    fracao da caixa do carimbo (nao da pagina), o que garante escala
    proporcional ao tamanho escolhido pelo usuario.
    """
    documento = fitz.open(caminho_pdf_entrada)
    try:
        pagina = documento[int(posicao["pagina"]) - 1]
        largura_pagina, altura_pagina = pagina.rect.width, pagina.rect.height

        caixa_x0 = largura_pagina * posicao["x"]
        caixa_y0 = altura_pagina * posicao["y"]
        caixa_largura = largura_pagina * posicao["largura"]
        caixa_altura = altura_pagina * posicao["altura"]

        pagina.draw_rect(
            fitz.Rect(caixa_x0, caixa_y0, caixa_x0 + caixa_largura, caixa_y0 + caixa_altura),
            color=(0, 0, 0),
            width=1,
        )

        for campo in template.campos:
            _desenhar_campo(pagina, campo, valores, caixa_x0, caixa_y0, caixa_largura, caixa_altura)

        caminho_pdf_saida.parent.mkdir(parents=True, exist_ok=True)
        documento.save(caminho_pdf_saida)
    finally:
        documento.close()


def _desenhar_campo(
    pagina: "fitz.Page",
    campo,
    valores: dict[str, str],
    caixa_x0: float,
    caixa_y0: float,
    caixa_largura: float,
    caixa_altura: float,
) -> None:
    campo_x0 = caixa_x0 + caixa_largura * campo.x
    campo_y0 = caixa_y0 + caixa_altura * campo.y
    campo_largura = caixa_largura * campo.largura
    campo_altura = caixa_altura * campo.altura
    campo_rect = fitz.Rect(campo_x0, campo_y0, campo_x0 + campo_largura, campo_y0 + campo_altura)

    pagina.draw_rect(campo_rect, color=(0, 0, 0), width=0.5)

    valor = valores.get(campo.chave, "")
    texto = f"{campo.rotulo}: {valor}" if valor else campo.rotulo
    tamanho_fonte = max(caixa_altura * campo.tamanho_fonte_relativo, _TAMANHO_FONTE_MINIMO)

    margem = _MARGEM_INTERNA_PONTOS
    area_texto = fitz.Rect(
        campo_rect.x0 + margem,
        campo_rect.y0 + margem,
        campo_rect.x1 - margem,
        campo_rect.y1 - margem,
    )

    # insert_textbox nao encolhe sozinho: se o texto nao couber (nem
    # quebrando linha) na largura da caixa, ele simplesmente nao desenha
    # nada - falha silenciosa. Encolhe a fonte ate caber numa linha antes
    # de desenhar, para nunca deixar um campo em branco por overflow.
    # get_text_length() e uma estimativa - por isso reduz em passos com
    # uma margem de seguranca, em vez de confiar num unico calculo exato.
    while (
        tamanho_fonte > _TAMANHO_FONTE_MINIMO
        and fitz.get_text_length(texto, fontname="helv", fontsize=tamanho_fonte)
        > area_texto.width * 0.92
    ):
        tamanho_fonte = max(tamanho_fonte * 0.9, _TAMANHO_FONTE_MINIMO)

    pagina.insert_textbox(area_texto, texto, fontsize=tamanho_fonte, fontname="helv")
