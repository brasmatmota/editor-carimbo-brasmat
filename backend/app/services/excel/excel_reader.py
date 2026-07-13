"""
Leitura e parsing da planilha Excel exportada do ERP.

Responsabilidade unica: transformar o arquivo .xlsx em uma lista de
registros estruturados (codigo, pedido, item, os, quantidade, cliente,
entrega). Nao faz matching com PDFs (ver services/matching) nem grava
nada em banco (ver models/db) - apenas le e valida.
"""
import re
from datetime import date, datetime, time
from pathlib import Path

from openpyxl import load_workbook
from pydantic import BaseModel


class RegistroExcel(BaseModel):
    """Uma linha da planilha, ja validada e tipada."""

    codigo_interno: str
    pedido: str | None = None
    item: str | None = None
    os: str | None = None
    quantidade: float | None = None
    cliente: str | None = None
    entrega: str | None = None


class PlanilhaInvalidaError(Exception):
    """Levantado quando a planilha nao tem as colunas minimas esperadas."""


# Mapeia nome do campo -> possiveis nomes de cabecalho na planilha do ERP.
# Mantido como lista (nao dict 1:1) porque o ERP pode variar o texto exato
# do cabecalho entre exportacoes; comparar por nome evita depender da
# posicao fixa da coluna. Os nomes reais vieram do ERP do proprio cliente
# (nao seguem nomenclatura generica): "OS" fica na coluna "Nº Serviço" e
# "Quantidade" na coluna "Qtde Solicitada". Cliente e Pedido/Item nao tem
# coluna propria - vem embutidos no texto livre da coluna "Rastreio" (ver
# services/matching ou onde essa extracao for implementada).
_ALIAS_COLUNAS: dict[str, list[str]] = {
    "codigo_interno": ["codigo interno", "codigo", "código interno", "código"],
    "pedido": ["pedido"],
    "item": ["item"],
    "os": [
        "os",
        "nº serviço",
        "n° serviço",
        "no serviço",
        "numero serviço",
        "número serviço",
        "nº de serviço",
        "n° de serviço",
    ],
    "quantidade": ["quantidade", "qtd", "qtde", "quantidade solicitada", "qtde solicitada"],
    "cliente": ["cliente", "rastreio"],
    "entrega": ["entrega", "data de entrega", "data entrega"],
}


# A coluna "Rastreio" deste ERP nao traz so o cliente: e um texto livre
# com varios dados embutidos, ex:
#   "Orc.5580 - METALAC  - Ped:2607928/1 - Qtde:1 - Prev. Entrega Orc: ..."
# Confirmado com o cliente em duas planilhas reais de pedidos diferentes
# (nomes de cliente com uma ou mais palavras). Se um dia vier fora desse
# padrao, mantem o texto bruto como cliente em vez de arriscar um parse
# errado silencioso.
_PADRAO_RASTREIO = re.compile(r"Orc\.\S+\s*-\s*(?P<cliente>.+?)\s*-\s*Ped:(?P<pedido>\S+)")


def _extrair_cliente_e_pedido_do_rastreio(texto: str) -> tuple[str, str | None]:
    resultado = _PADRAO_RASTREIO.search(texto)
    if resultado is None:
        return texto, None
    return resultado.group("cliente").strip(), resultado.group("pedido").strip()


def _normalizar(texto: str) -> str:
    return texto.strip().lower()


def _mapear_cabecalho(cabecalho: list[str]) -> dict[str, int]:
    """Descobre em qual coluna (indice) esta cada campo esperado."""
    normalizados = [_normalizar(c) if c else "" for c in cabecalho]
    mapa: dict[str, int] = {}
    for campo, aliases in _ALIAS_COLUNAS.items():
        for indice, nome_coluna in enumerate(normalizados):
            if nome_coluna in aliases:
                mapa[campo] = indice
                break
    return mapa


def ler_planilha(caminho: Path) -> list[RegistroExcel]:
    """Le o arquivo Excel e retorna os registros validados.

    Mapeia colunas pelo nome do cabecalho (nao pela posicao), para tolerar
    pequenas variacoes de layout entre exportacoes do ERP. A unica coluna
    obrigatoria e "codigo_interno" - e ela que sera usada no matching com
    os PDFs (ver services/matching).
    """
    # Workbook read_only mantem o arquivo .xlsx aberto internamente ate
    # workbook.close() ser chamado - sem isso, o handle vaza e trava o
    # arquivo (visivel no Windows: impossivel sobrescrever/apagar depois).
    workbook = load_workbook(caminho, read_only=True, data_only=True)
    try:
        planilha = workbook.active

        linhas = planilha.iter_rows(values_only=True)
        cabecalho = next(linhas, None)
        if cabecalho is None:
            raise PlanilhaInvalidaError("A planilha esta vazia.")

        mapa_colunas = _mapear_cabecalho(list(cabecalho))
        if "codigo_interno" not in mapa_colunas:
            raise PlanilhaInvalidaError(
                "Nao foi encontrada uma coluna de codigo interno (ex: 'Codigo Interno')."
            )

        registros: list[RegistroExcel] = []
        for linha in linhas:
            if linha is None or all(valor is None for valor in linha):
                continue

            def valor_de(campo: str) -> object | None:
                indice = mapa_colunas.get(campo)
                return linha[indice] if indice is not None and indice < len(linha) else None

            codigo = valor_de("codigo_interno")
            if codigo is None:
                continue

            pedido_coluna = _como_texto(valor_de("pedido"))
            cliente_bruto = _como_texto(valor_de("cliente"))
            cliente, pedido_do_rastreio = (
                _extrair_cliente_e_pedido_do_rastreio(cliente_bruto)
                if cliente_bruto
                else (None, None)
            )

            registros.append(
                RegistroExcel(
                    codigo_interno=str(codigo).strip(),
                    # Prefere uma coluna "Pedido" de verdade quando existir;
                    # na ausencia dela, usa o pedido/item embutido no
                    # "Rastreio" (ja vem no formato "2607928/1").
                    pedido=pedido_coluna or pedido_do_rastreio,
                    item=_como_texto(valor_de("item")),
                    os=_como_texto(valor_de("os")),
                    quantidade=_como_numero(valor_de("quantidade")),
                    cliente=cliente,
                    entrega=_como_texto(valor_de("entrega")),
                )
            )

        return registros
    finally:
        workbook.close()


def _como_texto(valor: object | None) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        # Celulas de data no Excel viram datetime "a meia-noite" no
        # openpyxl mesmo quando so a data importa (ex: "Entrega") - sem
        # isso, o carimbo mostraria "2026-07-31 00:00:00" em vez da data.
        if valor.time() == time.min:
            return valor.date().isoformat()
        return valor.isoformat(sep=" ")
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor).strip()


def _como_numero(valor: object | None) -> float | None:
    if valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None
