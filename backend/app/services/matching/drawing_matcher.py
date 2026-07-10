"""
Associacao automatica entre linhas do Excel e arquivos PDF.

Estrategia: casar `codigo_interno` do Excel com o nome do arquivo PDF,
tolerando duas diferencas reais observadas no ERP:

- sufixo de revisao no codigo que nao aparece no arquivo
  (ex: "CF072545 V" -> arquivo "CF072545.pdf");
- prefixo no codigo que o arquivo omite, usando so a parte final
  (ex: "FE0G02010 V" -> arquivo "G02010.pdf").

Casos sem correspondencia devem ser reportados ao usuario, nunca falhar
silenciosamente.
"""
import re
from dataclasses import dataclass
from pathlib import Path

from app.services.excel.excel_reader import RegistroExcel

# Sufixo de revisao: espaco seguido de uma letra e, opcionalmente, digitos
# (ex: " V", " A2"). Removido antes de comparar, pois marca uma revisao
# do desenho no ERP, não faz parte do nome do arquivo.
_SUFIXO_REVISAO = re.compile(r"\s+[A-Za-z]\d*$")

# Abaixo desse tamanho, aceitar o nome do arquivo como "final do codigo"
# fica arriscado demais (chance real de casar por acidente com um trecho
# curto que aparece em varios codigos diferentes).
_TAMANHO_MINIMO_PARA_CASAMENTO_PARCIAL = 4


@dataclass
class ResultadoAssociacao:
    """Resultado da tentativa de associar um registro do Excel a um PDF."""

    registro: RegistroExcel
    caminho_pdf: Path | None
    encontrado: bool


def _normalizar(codigo: str) -> str:
    """Remove o sufixo de revisao e padroniza para comparacao."""
    return _SUFIXO_REVISAO.sub("", codigo.strip()).upper()


def associar(registros: list[RegistroExcel], pasta_pdfs: Path) -> list[ResultadoAssociacao]:
    """Associa cada registro do Excel ao PDF correspondente na pasta.

    Primeiro tenta casamento exato (apos normalizar). Se nao encontrar,
    aceita o PDF cujo nome normalizado seja o final do codigo
    normalizado - e, havendo mais de um candidato, escolhe sempre o
    nome mais longo (mais especifico), para reduzir o risco de casar
    com um trecho curto por coincidencia.
    """
    pdfs = [arquivo for arquivo in pasta_pdfs.glob("*.pdf") if arquivo.is_file()]
    pdfs_por_nome = {_normalizar(arquivo.stem): arquivo for arquivo in pdfs}

    resultados: list[ResultadoAssociacao] = []
    for registro in registros:
        codigo_normalizado = _normalizar(registro.codigo_interno)

        pdf = pdfs_por_nome.get(codigo_normalizado)
        if pdf is None:
            candidatos = [
                arquivo
                for nome, arquivo in pdfs_por_nome.items()
                if len(nome) >= _TAMANHO_MINIMO_PARA_CASAMENTO_PARCIAL
                and codigo_normalizado.endswith(nome)
            ]
            if candidatos:
                pdf = max(candidatos, key=lambda arquivo: len(arquivo.stem))

        resultados.append(
            ResultadoAssociacao(registro=registro, caminho_pdf=pdf, encontrado=pdf is not None)
        )

    return resultados
