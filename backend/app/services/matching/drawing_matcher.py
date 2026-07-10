"""
Associacao automatica entre linhas do Excel e arquivos PDF.

Estrategia: casar `codigo_interno` do Excel com o nome do arquivo PDF
(ignorando extensao e diferencas de maiusculas/case). Casos sem
correspondencia devem ser reportados ao usuario, nunca falhar
silenciosamente.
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

    A comparacao e feita pelo nome do arquivo (sem extensao), ignorando
    maiusculas/minusculas, pois e assim que o codigo interno aparece nos
    PDFs recebidos (ex: "FE0G36455" -> "FE0G36455.pdf" ou "fe0g36455.PDF").
    """
    pdfs_por_nome = {
        arquivo.stem.lower(): arquivo
        for arquivo in pasta_pdfs.glob("*.pdf")
        if arquivo.is_file()
    }

    resultados: list[ResultadoAssociacao] = []
    for registro in registros:
        pdf = pdfs_por_nome.get(registro.codigo_interno.lower())
        resultados.append(
            ResultadoAssociacao(registro=registro, caminho_pdf=pdf, encontrado=pdf is not None)
        )

    return resultados
