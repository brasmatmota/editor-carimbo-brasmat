"""Contratos de API para o recurso Desenho (espelha app/models/desenho.py)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProcessarEntrada(BaseModel):
    """Corpo (opcional) de POST /desenhos/processar.

    `nomes_pdfs` restringe o matching aos PDFs enviados NESTA sessao (a
    tela manda a lista que ela acumulou). Sem isso, um item novo da
    planilha casava sozinho com um PDF que ja estava no bucket de uma
    sessao antiga - risco de imprimir um desenho desatualizado (Vinicius,
    2026-09-01). `None`/omitido = casa com todos (compatibilidade)."""

    nomes_pdfs: list[str] | None = Field(default=None)


class CandidatosEntrada(BaseModel):
    """Corpo de POST /desenhos/candidatos: os codigos da planilha e os
    caminhos (relativos) de todos os arquivos da pasta de desenhos que o
    navegador varreu. So nomes - os arquivos em si ficam no PC."""

    codigos: list[str]
    caminhos: list[str]


class CandidatosRead(BaseModel):
    codigo_interno: str
    codigo_normalizado: str
    arquivos: list[str]


class ExcluirLoteEntrada(BaseModel):
    ids: list[int] = Field(min_length=1)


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
    motivo_recarimbo: str | None = None
