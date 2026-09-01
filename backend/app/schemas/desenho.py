"""Contratos de API para o recurso Desenho (espelha app/models/desenho.py)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DesenhoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo_interno: str
    tipo: str  # "desenho" | "bucha"
    pedido: str | None
    item: str | None
    os: str | None
    quantidade: float | None
    cliente: str | None
    entrega: str | None
    nome_arquivo_pdf: str | None
    encontrado: bool
    carimbado: bool
    carimbado_em: datetime | None
    impresso: bool
    impresso_em: datetime | None
    marcacoes_gravadas: bool
    marcacoes_gravadas_em: datetime | None
    cor_impressao: str | None = None
