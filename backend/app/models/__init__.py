"""
Agrega todos os models para que `Base.metadata` os conheca ao criar as
tabelas. Todo novo model deve ser importado aqui.
"""
from app.models.desenho import Desenho
from app.models.layout import Layout
from app.models.marcacao import Marcacao
from app.models.recorte import Recorte

__all__ = ["Desenho", "Layout", "Marcacao", "Recorte"]
