"""Contratos de entrada/saida do login."""
from pydantic import BaseModel


class LoginEntrada(BaseModel):
    username: str
    password: str


class LoginResposta(BaseModel):
    access_token: str
    token_type: str = "bearer"
