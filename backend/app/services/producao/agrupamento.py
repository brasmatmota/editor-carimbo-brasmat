"""
Agrupamento de desenhos ja carimbados para impressao em lote, por cor
de papel (ver cor_impressao.py). Monta um ZIP em memoria com os PDFs
gerados de um grupo, prontos para imprimir ou anexar num e-mail.

Uma vez carimbado, o desenho nao precisa mais ficar preso ao pedido ou
cliente de origem - o agrupamento e so pela cor de impressao.
"""
import io
import zipfile
from pathlib import Path

import fitz


def montar_zip(caminhos_pdf: list[Path]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_arquivo:
        for caminho in caminhos_pdf:
            zip_arquivo.write(caminho, arcname=caminho.name)
    return buffer.getvalue()


def mesclar_pdfs(caminhos_pdf: list[Path]) -> bytes:
    """Concatena varios PDFs ja carimbados num unico PDF multi-pagina -
    para abrir/imprimir/anexar um grupo inteiro de uma vez, em vez de um
    arquivo por desenho.
    """
    mesclado = fitz.open()
    try:
        for caminho in caminhos_pdf:
            with fitz.open(caminho) as origem:
                mesclado.insert_pdf(origem)
        return mesclado.tobytes()
    finally:
        mesclado.close()
