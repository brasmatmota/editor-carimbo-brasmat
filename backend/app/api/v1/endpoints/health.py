"""Endpoint de verificacao de saude da API."""
from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Verifica se a API esta no ar")
def health_check() -> dict[str, str]:
    """Retorna status simples - usado para checar se o backend esta rodando."""
    return {"status": "ok", "service": "editor-carimbo-backend"}
