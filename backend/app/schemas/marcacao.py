"""Contratos de API para o recurso Marcacao (espelha app/models/marcacao.py)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Ponto(BaseModel):
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)


class MarcacaoEntrada(BaseModel):
    """Corpo enviado pelo frontend ao criar ou editar uma marcacao."""

    pagina: int = 1
    tipo: Literal["grifo", "rabisco"]
    # Grifo e sempre uma reta (2 pontos); rabisco tem 2+ (um por posicao
    # capturada durante o arraste).
    pontos: list[Ponto] = Field(..., min_length=2)
    espessura: float = Field(..., gt=0.0, le=50.0)


class MarcacaoRead(MarcacaoEntrada):
    model_config = ConfigDict(from_attributes=True)

    id: int
    desenho_id: int
