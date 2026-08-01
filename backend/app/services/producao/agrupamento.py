"""
Agrupamento de desenhos ja carimbados para impressao em lote, por cor
de papel (ver cor_impressao.py). Monta um ZIP em memoria com os PDFs
gerados de um grupo, prontos para imprimir ou anexar num e-mail.

Uma vez carimbado, o desenho nao precisa mais ficar preso ao pedido ou
cliente de origem - o agrupamento e so pela cor de impressao. Trabalha
com bytes (nao caminhos de disco) - os PDFs gerados vem do Supabase
Storage (ver app/storage).
"""
import io
import zipfile

import fitz


def montar_zip(arquivos: list[tuple[str, bytes]]) -> bytes:
    """`arquivos` e uma lista de (nome_do_arquivo, conteudo)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_arquivo:
        for nome, conteudo in arquivos:
            zip_arquivo.writestr(nome, conteudo)
    return buffer.getvalue()


def mesclar_pdfs(conteudos_pdf: list[bytes]) -> bytes:
    """Concatena varios PDFs ja carimbados num unico PDF multi-pagina -
    para abrir/imprimir/anexar um grupo inteiro de uma vez, em vez de um
    arquivo por desenho.
    """
    mesclado = fitz.open()
    try:
        for conteudo in conteudos_pdf:
            with fitz.open(stream=conteudo, filetype="pdf") as origem:
                mesclado.insert_pdf(origem)
        return mesclado.tobytes()
    finally:
        mesclado.close()
