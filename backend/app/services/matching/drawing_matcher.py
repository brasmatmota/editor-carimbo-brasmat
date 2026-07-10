"""
Associacao automatica entre linhas do Excel e arquivos PDF.

Estrategia: casar `codigo_interno` do Excel com o nome do arquivo PDF
(ignorando extensao e diferencas de maiusculas/case). Casos sem
correspondencia devem ser reportados ao usuario, nunca falhar
silenciosamente.

Implementacao completa prevista para a etapa "Upload".
"""
from dataclasses import dataclass
from pathlib import Path

from app.services.excel.excel_reader import RegistroExcel


@dataclass
class ResultadoAssociacao:
    """Resultado da tentativa de associar um registro do Excel a um PDF."""

    registro: RegistroExcel
    caminho_pdf: Path | None
    encontrado: bool


def associar(registros: list[RegistroExcel], pasta_pdfs: Path) -> list[ResultadoAssociacao]:
    """Associa cada registro do Excel ao PDF correspondente na pasta.

    TODO (etapa Upload): implementar a busca case-insensitive por nome
    de arquivo e retornar tambem os PDFs orfaos (sem linha no Excel).
    """
    raise NotImplementedError("Sera implementado na etapa de Upload")
