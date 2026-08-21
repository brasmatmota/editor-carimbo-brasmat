"""Helper compartilhado pelos testes de integracao da API.

Todo endpoint sob `/api/v1/desenhos` e `/api/v1/uploads` exige um Bearer
JWT desde 2026-08-02 (ver app/core/security.py) - sem isso, todo teste
que usa um `TestClient(app)` cru recebe 401 em vez do status esperado.
Centralizado aqui para nao repetir a geracao de token em cada arquivo de
teste (e para so precisar corrigir num lugar se a autenticacao mudar).
"""
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import criar_token
from app.main import app


def cliente_autenticado() -> TestClient:
    """TestClient com o header Authorization ja preenchido.

    O token e assinado com o mesmo `auth_jwt_secret` real (lido do
    `.env`) que a aplicacao usa pra validar - nao precisa de senha nem
    de um usuario "de teste" separado, ja que o login e unico
    compartilhado (sem tabela de usuarios) e o payload so carrega o
    username como identificador simbolico.
    """
    settings = get_settings()
    token = criar_token(settings.auth_username)
    client = TestClient(app)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client
