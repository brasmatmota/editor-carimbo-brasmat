"""
Leitura e parsing da planilha Excel exportada do ERP.

Responsabilidade unica: transformar o arquivo .xlsx em uma lista de
registros estruturados (codigo, pedido, item, os, quantidade, cliente,
entrega). Nao faz matching com PDFs (ver services/matching) nem grava
nada em banco (ver models/db) - apenas le e valida.
"""
import re
from datetime import date, datetime, time
from io import BytesIO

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
    # Codigo terminado em " I": fora da fila de carimbo (so venda), mas
    # registrado para a conferencia com o pedido do cliente.
    industrializacao: bool = False


# Codigo terminado em " I" e item de industrializacao no ERP. O carimbo
# e so para desenhos de VENDA (regra do Vinicius, 2026-10-30): essas linhas
# saem marcadas (RegistroExcel.industrializacao) e nao entram na fila, mas
# ficam registradas para a conferencia com o pedido do cliente.
_SUFIXO_INDUSTRIALIZACAO = re.compile(r"\s+I$", re.IGNORECASE)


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
#
# O "Ped:" vem no formato "pedido/item" (ex: "2607928/1"). O grupo "item"
# e opcional porque foi visto pelo menos um caso real sem o "/item" (so
# "Ped:4500603602"). Separar os dois aqui (em vez de guardar a string
# inteira em `pedido`, como acontecia ate 2026-08-20) e essencial: a
# identidade de um Desenho e (codigo_interno, pedido) - ver models/desenho.py
# - entao se a mesma ordem as vezes chega com colunas "Pedido"/"Item"
# separadas e as vezes so via Rastreio, os dois caminhos precisam produzir
# o MESMO valor de `pedido` (sem o item embutido), senao o upsert por
# chave composta nao reconhece que e o mesmo item e cria uma linha
# duplicada (bug real, encontrado 2026-08-20 no pedido 4500603602/10).
_PADRAO_RASTREIO = re.compile(
    r"Orc\.\S+\s*-\s*(?P<cliente>.+?)\s*-\s*Ped:(?P<pedido>[^/\s]+)(?:/(?P<item>\S+))?"
)


def _extrair_cliente_pedido_e_item_do_rastreio(
    texto: str,
) -> tuple[str, str | None, str | None]:
    resultado = _PADRAO_RASTREIO.search(texto)
    if resultado is None:
        return texto, None, None
    cliente = resultado.group("cliente").strip()
    pedido = resultado.group("pedido").strip()
    item = resultado.group("item")
    return cliente, pedido, item.strip() if item else None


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


def ler_planilha(conteudo: bytes) -> list[RegistroExcel]:
    """Le os bytes do arquivo Excel e retorna os registros validados.

    Recebe bytes (nao um caminho de disco) porque o arquivo vive no
    Supabase Storage, nao em disco local (ver app/storage). Mapeia
    colunas pelo nome do cabecalho (nao pela posicao), para tolerar
    pequenas variacoes de layout entre exportacoes do ERP. A unica coluna
    obrigatoria e "codigo_interno" - e ela que sera usada no matching com
    os PDFs (ver services/matching).
    """
    workbook = load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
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
            item_coluna = _como_texto(valor_de("item"))
            cliente_bruto = _como_texto(valor_de("cliente"))
            cliente, pedido_do_rastreio, item_do_rastreio = (
                _extrair_cliente_pedido_e_item_do_rastreio(cliente_bruto)
                if cliente_bruto
                else (None, None, None)
            )

            registros.append(
                RegistroExcel(
                    codigo_interno=str(codigo).strip(),
                    # Prefere uma coluna "Pedido"/"Item" de verdade quando
                    # existir; na ausencia delas, usa o pedido e o item
                    # extraidos separadamente do "Rastreio" (ver comentario
                    # acima de _PADRAO_RASTREIO sobre por que os dois
                    # caminhos precisam concordar no valor de `pedido`).
                    pedido=pedido_coluna or pedido_do_rastreio,
                    item=item_coluna or item_do_rastreio,
                    os=_como_texto(valor_de("os")),
                    quantidade=_como_numero(valor_de("quantidade")),
                    cliente=cliente,
                    entrega=_como_texto(valor_de("entrega")),
                    industrializacao=bool(_SUFIXO_INDUSTRIALIZACAO.search(str(codigo).strip())),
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
