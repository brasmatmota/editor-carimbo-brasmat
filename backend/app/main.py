"""
Ponto de entrada da aplicacao FastAPI.

Responsabilidade: montar o app, configurar CORS e registrar o router
principal. Nenhuma logica de negocio deve viver aqui.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401 - registra os models em Base.metadata
from app.api.v1.router import api_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name)

# Schema do banco e gerenciado via Alembic (backend/alembic/), nao mais
# criado/alterado pela aplicacao em runtime - rode `alembic upgrade head`
# apos clonar o repo ou apos qualquer mudanca de schema.

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", summary="Raiz da API")
def root() -> dict[str, str]:
    """Endpoint raiz, apenas confirma que a aplicacao subiu."""
    return {"app": settings.app_name, "docs": "/docs"}
