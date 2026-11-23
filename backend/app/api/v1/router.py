"""
Router agregador da API v1.

Cada novo grupo de endpoints (excel, pdfs, desenhos, carimbo) deve ser
criado como um router proprio em app/api/v1/endpoints/ e incluido aqui.
Isso mantem cada arquivo de rotas pequeno e focado em um unico recurso.
"""
from fastapi import APIRouter, Depends

from app.api.v1.endpoints import auth, buchas, desenhos, health, pedidos_cliente, uploads
from app.core.security import exigir_autenticacao

api_router = APIRouter()

# Publicos: sem essas duas rotas, ninguem consegue nem fazer login.
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# Protegidos: exigem o token do login compartilhado (ver app/core/security.py).
_protegido = [Depends(exigir_autenticacao)]
api_router.include_router(
    uploads.router, prefix="/uploads", tags=["uploads"], dependencies=_protegido
)
api_router.include_router(
    desenhos.router, prefix="/desenhos", tags=["desenhos"], dependencies=_protegido
)
api_router.include_router(
    buchas.router, prefix="/buchas", tags=["buchas"], dependencies=_protegido
)
api_router.include_router(
    pedidos_cliente.router, prefix="/pedidos-cliente", tags=["pedidos-cliente"], dependencies=_protegido
)

# Proximos routers a incluir aqui, conforme as etapas avancam:
# api_router.include_router(carimbo.router, prefix="/carimbo", tags=["carimbo"])
