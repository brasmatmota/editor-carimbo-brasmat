"""
Agrega todos os models para que `Base.metadata` os conheca ao criar as
tabelas. Todo novo model deve ser importado aqui.
"""
from app.models.desenho import Desenho
from app.models.especificacao_bucha import EspecificacaoBucha
from app.models.item_industrializacao import ItemIndustrializacao
from app.models.layout import Layout
from app.models.marcacao import Marcacao
from app.models.pedido_cliente import PedidoCliente
from app.models.posicao_conhecida import PosicaoConhecida
from app.models.recorte import Recorte

__all__ = [
    "Desenho",
    "EspecificacaoBucha",
    "ItemIndustrializacao",
    "Layout",
    "Marcacao",
    "PedidoCliente",
    "PosicaoConhecida",
    "Recorte",
]
