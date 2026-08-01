"""Contrato de entrada para o envio do lote carimbado por e-mail."""
from pydantic import BaseModel


class EnviarEmailEntrada(BaseModel):
    destinatario: str | None = None
