"""
Gravacao do carimbo no PDF.

Responsabilidade unica: dado um TemplateCarimbo (app/stamp/schema.py)
preenchido com valores e uma posicao/tamanho confirmados pelo usuario,
desenhar o carimbo (linhas, textos, bordas) diretamente no PDF via
PyMuPDF. Este modulo NUNCA decide a posicao - apenas recebe a posicao
ja validada pelo usuario e desenha.

Implementacao completa prevista para a etapa "Geracao final".
"""
from pathlib import Path

from app.stamp.schema import TemplateCarimbo


def gravar_carimbo(
    caminho_pdf_entrada: Path,
    caminho_pdf_saida: Path,
    template: TemplateCarimbo,
    valores: dict[str, str],
    posicao: dict[str, float],
) -> None:
    """Desenha o carimbo preenchido no PDF e salva o resultado.

    TODO (etapa Geracao): implementar renderizacao proporcional dos
    campos do template usando PyMuPDF (fitz.Page.insert_textbox / draw_rect).
    """
    raise NotImplementedError("Sera implementado na etapa de Geracao final")
