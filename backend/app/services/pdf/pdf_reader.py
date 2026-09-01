"""
Leitura de PDFs (extracao de texto) para exibicao/parsing.

Usa PyMuPDF (fitz). Nao faz nenhuma escrita no arquivo - isso e
responsabilidade de pdf_writer.py. Trabalha com bytes (o PDF vem do
Supabase Storage, ver app/storage).
"""
import fitz


def extrair_texto(conteudo_pdf: bytes) -> str:
    """Texto de todas as paginas, uma por linha em branco entre elas.

    Retorna "" quando o PDF nao tem camada de texto (ex: gerado por
    "Imprimir para PDF" com o texto convertido em vetor, ou escaneado) -
    o chamador decide o que fazer (cair para entrada manual).
    """
    with fitz.open(stream=conteudo_pdf, filetype="pdf") as documento:
        return "\n".join(pagina.get_text() for pagina in documento)


def contar_paginas(conteudo_pdf: bytes) -> int:
    with fitz.open(stream=conteudo_pdf, filetype="pdf") as documento:
        return documento.page_count
