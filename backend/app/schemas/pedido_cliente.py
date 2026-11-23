"""Contratos de API da conferencia do pedido do cliente."""
from datetime import datetime

from pydantic import BaseModel


class ItemConferidoRead(BaseModel):
    item: str
    codigo: str
    quantidade: float
    tipo: str  # "venda" | "industrializacao"
    situacao: str  # "ok" | "faltando"
    divergencias: list[str]


class ConferenciaRead(BaseModel):
    id: int
    numero: str
    cliente: str
    nome_arquivo: str
    enviado_em: datetime
    total_itens: int
    faltando_venda: int
    faltando_industrializacao: int
    com_divergencia: int
    sobrando: list[str]
    itens: list[ItemConferidoRead]


class ErroAnexo(BaseModel):
    arquivo: str
    mensagem: str


class ResultadoAnexos(BaseModel):
    conferencias: list[ConferenciaRead]
    erros: list[ErroAnexo]
