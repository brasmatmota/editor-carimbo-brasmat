"""
Endpoint de login - unico, sem cadastro de conta (login compartilhado,
credenciais configuradas em backend/.env - ver app/core/security.py).
"""
from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.core.security import criar_token, verificar_senha
from app.schemas.auth import LoginEntrada, LoginResposta

router = APIRouter()


@router.post("/login", summary="Autentica com o login compartilhado e retorna um token")
def login(entrada: LoginEntrada) -> LoginResposta:
    settings = get_settings()
    if entrada.username != settings.auth_username or not verificar_senha(entrada.password):
        raise HTTPException(401, "Usuario ou senha invalidos.")

    return LoginResposta(access_token=criar_token(entrada.username))
