"""
Associacao automatica entre linhas do Excel e arquivos PDF.

Estrategia: casar `codigo_interno` do Excel com o nome do arquivo PDF,
tolerando tres diferencas reais observadas no ERP e nos arquivos de
diferentes clientes:

- sufixo de revisao no codigo que nao aparece no arquivo
  (ex: "CF072545 V" -> arquivo "CF072545.pdf");
- prefixo no codigo que o arquivo omite, usando so a parte final
  (ex: "FE0G02010 V" -> arquivo "G02010.pdf");
- texto extra no NOME DO ARQUIVO, depois do codigo (ex: "CF115983 V" ->
  arquivo "CF115983 Ped.2609105.pdf"; ou clientes que anexam "TESTE",
  "REV_01" etc ao nome). Limitacao conhecida: se houver mais de um
  arquivo assim para o mesmo codigo, o sistema nao tem como saber qual
  e o correto - escolhe o de texto extra mais curto (mais proximo do
  codigo) e segue em frente. Resolver essa ambiguidade de verdade exige
  um jeito de o usuario escolher manualmente, o que fica para uma
  proxima etapa.

Casos sem correspondencia devem ser reportados ao usuario, nunca falhar
silenciosamente.
"""
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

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
    nome_pdf: str | None
    encontrado: bool


def _normalizar(codigo: str) -> str:
    """Remove o sufixo de revisao e padroniza para comparacao."""
    return _SUFIXO_REVISAO.sub("", codigo.strip()).upper()


def _stem(nome_arquivo: str) -> str:
    return PurePosixPath(nome_arquivo).stem


def associar(registros: list[RegistroExcel], nomes_pdfs: list[str]) -> list[ResultadoAssociacao]:
    """Associa cada registro do Excel ao PDF correspondente, dado os nomes
    de arquivo disponiveis (do Supabase Storage - ver app/storage).

    Primeiro tenta casamento exato (apos normalizar). Se nao encontrar,
    tenta duas tolerancias nesta ordem:

    1. o nome do arquivo e o final do codigo (arquivo omite um prefixo)
       - havendo mais de um candidato, escolhe o nome mais longo (mais
         especifico), para reduzir o risco de casar com um trecho curto
         por coincidencia;
    2. o codigo e o inicio do nome do arquivo (arquivo tem texto extra
       depois do codigo) - havendo mais de um candidato, escolhe o nome
       mais curto (mais proximo do codigo, menos texto extra sobrando).
    """
    pdfs_por_nome = {_normalizar(_stem(nome)): nome for nome in nomes_pdfs}

    resultados: list[ResultadoAssociacao] = []
    for registro in registros:
        codigo_normalizado = _normalizar(registro.codigo_interno)

        nome_pdf = pdfs_por_nome.get(codigo_normalizado)

        if nome_pdf is None:
            candidatos_prefixo_omitido = [
                nome
                for chave, nome in pdfs_por_nome.items()
                if len(chave) >= _TAMANHO_MINIMO_PARA_CASAMENTO_PARCIAL
                and codigo_normalizado.endswith(chave)
            ]
            if candidatos_prefixo_omitido:
                nome_pdf = max(candidatos_prefixo_omitido, key=lambda nome: len(_stem(nome)))

        if nome_pdf is None and len(codigo_normalizado) >= _TAMANHO_MINIMO_PARA_CASAMENTO_PARCIAL:
            candidatos_texto_extra = [
                nome for chave, nome in pdfs_por_nome.items() if chave.startswith(codigo_normalizado)
            ]
            if candidatos_texto_extra:
                nome_pdf = min(candidatos_texto_extra, key=lambda nome: len(_stem(nome)))

        resultados.append(
            ResultadoAssociacao(registro=registro, nome_pdf=nome_pdf, encontrado=nome_pdf is not None)
        )

    return resultados
