"""Base declarativa compartilhada por todos os models do dominio."""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Classe base para todos os models ORM da aplicacao."""
