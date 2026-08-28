"""Contratos de API para o recurso Recorte (espelha app/models/recorte.py)."""
from pydantic import BaseModel, ConfigDict, Field


class RecorteEntrada(BaseModel):
    """Corpo enviado pelo frontend ao criar ou editar um recorte."""

    pagina: int = 1
    origem_x: float = Field(..., ge=0.0, le=1.0)
    origem_y: float = Field(..., ge=0.0, le=1.0)
    origem_largura: float = Field(..., gt=0.0, le=1.0)
    origem_altura: float = Field(..., gt=0.0, le=1.0)
    destino_x: float = Field(..., ge=0.0, le=1.0)
    destino_y: float = Field(..., ge=0.0, le=1.0)
    apagar_origem: bool = False


class RecorteRead(RecorteEntrada):
    model_config = ConfigDict(from_attributes=True)

    id: int
    desenho_id: int
