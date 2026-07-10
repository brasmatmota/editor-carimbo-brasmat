"""
Agrega todos os models para que `Base.metadata` os conheca ao criar as
tabelas. Todo novo model deve ser importado aqui.
"""
from app.models.desenho import Desenho

__all__ = ["Desenho"]
