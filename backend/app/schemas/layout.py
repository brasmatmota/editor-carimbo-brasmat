"""Contratos de API para o recurso Layout (espelha app/models/layout.py)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LayoutEntrada(BaseModel):
    """Corpo enviado pelo frontend ao salvar a posicao da caixa do carimbo."""

    pagina: int = 1
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    largura: float = Field(..., gt=0.0, le=1.0)
    altura: float = Field(..., gt=0.0, le=1.0)
    rotacao: float = 0.0
    alinhamento: Literal["esquerda", "centro", "direita"] = "esquerda"


class LayoutRead(LayoutEntrada):
    model_config = ConfigDict(from_attributes=True)

    id: int
    desenho_id: int
