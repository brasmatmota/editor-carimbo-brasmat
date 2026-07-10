"""
Leitura e parsing da planilha Excel exportada do ERP.

Responsabilidade unica: transformar o arquivo .xlsx em uma lista de
registros estruturados (codigo, pedido, item, op, quantidade, cliente,
entrega). Nao faz matching com PDFs (ver services/matching) nem grava
nada em banco (ver models/db) - apenas le e valida.

Implementacao completa prevista para a etapa "Upload".
"""
from pathlib import Path

from pydantic import BaseModel


class RegistroExcel(BaseModel):
    """Uma linha da planilha, ja validada e tipada."""

    codigo_interno: str
    pedido: str | None = None
    item: str | None = None
    op: str | None = None
    quantidade: float | None = None
    cliente: str | None = None
    entrega: str | None = None


def ler_planilha(caminho: Path) -> list[RegistroExcel]:
    """Le o arquivo Excel e retorna os registros validados.

    TODO (etapa Upload): implementar com openpyxl, mapeando colunas
    por nome de cabecalho (nao por posicao fixa) para tolerar pequenas
    variacoes de layout da planilha do ERP.
    """
    raise NotImplementedError("Sera implementado na etapa de Upload")
