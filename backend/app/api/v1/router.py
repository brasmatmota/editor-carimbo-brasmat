"""
Router agregador da API v1.

Cada novo grupo de endpoints (excel, pdfs, desenhos, carimbo) deve ser
criado como um router proprio em app/api/v1/endpoints/ e incluido aqui.
Isso mantem cada arquivo de rotas pequeno e focado em um unico recurso.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import desenhos, health, uploads

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(uploads.router, prefix="/uploads", tags=["uploads"])
api_router.include_router(desenhos.router, prefix="/desenhos", tags=["desenhos"])

# Proximos routers a incluir aqui, conforme as etapas avancam:
# api_router.include_router(carimbo.router, prefix="/carimbo", tags=["carimbo"])
