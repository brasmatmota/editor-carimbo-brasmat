"""
Autenticacao: login unico compartilhado, sem papeis/permissoes distintos
(decisao de produto - "todo mundo ve tudo" no app).

JWT em vez de sessao/cookie porque o deploy planejado tem frontend
(Vercel) e backend (Render) em origens diferentes - token no header
Authorization evita as complicacoes de cookie cross-origin (SameSite,
credentials, etc).
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

_bearer = HTTPBearer(auto_error=False)

_ALGORITMO = "HS256"
_VALIDADE_TOKEN = timedelta(days=30)


def verificar_senha(senha: str) -> bool:
    settings = get_settings()
    if not settings.auth_password_hash:
        return False
    return bcrypt.checkpw(senha.encode(), settings.auth_password_hash.encode())


def criar_token(username: str) -> str:
    settings = get_settings()
    expira_em = datetime.now(timezone.utc) + _VALIDADE_TOKEN
    payload = {"sub": username, "exp": expira_em}
    return jwt.encode(payload, settings.auth_jwt_secret, algorithm=_ALGORITMO)


def usuario_do_token(token: str) -> str | None:
    """Retorna o username se o token for valido e nao expirado, senao None."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.auth_jwt_secret, algorithms=[_ALGORITMO])
    except jwt.InvalidTokenError:
        return None
    return payload.get("sub")


def exigir_autenticacao(
    credenciais: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    """Dependency do FastAPI: protege uma rota exigindo um token valido no
    header `Authorization: Bearer <token>`. Aplicado a nivel de router
    (ver api/v1/router.py) - login/health continuam publicos.
    """
    username = usuario_do_token(credenciais.credentials) if credenciais else None
    if username is None:
        raise HTTPException(401, "Nao autenticado.")
    return username
