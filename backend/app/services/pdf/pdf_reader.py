"""
Leitura e renderizacao de PDFs para exibicao no visualizador.

Usa PyMuPDF (fitz) para extrair paginas como imagem (para o preview)
e metadados (dimensoes, numero de paginas). Nao faz nenhuma escrita
no arquivo - isso e responsabilidade de pdf_writer.py.

Implementacao completa prevista para a etapa "Visualizador de PDF".
"""
from pathlib import Path


def obter_metadados(caminho_pdf: Path) -> dict:
    """Retorna dimensoes e numero de paginas do PDF.

    TODO (etapa Visualizador): implementar com PyMuPDF.
    """
    raise NotImplementedError("Sera implementado na etapa de Visualizador de PDF")
