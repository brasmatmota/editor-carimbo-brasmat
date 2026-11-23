"""
Pedido de compra do cliente, anexado para conferir se todos os itens dele
vieram no relatorio do ERP (caso real: o relatorio veio so com os itens 1 a
5 de venda e o item 6 nunca foi para a producao).

Guarda o que foi lido do PDF (os itens) e o nome do PDF original no storage
- a conferencia em si e calculada na hora (services/pedido_cliente), porque
o relatorio pode chegar depois do pedido e a resposta muda sozinha.
"""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PedidoCliente(Base):
    __tablename__ = "pedidos_cliente"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Anexar de novo o mesmo pedido substitui o anterior (ex: pedido revisado).
    numero: Mapped[str] = mapped_column(String, unique=True, index=True)
    cliente: Mapped[str] = mapped_column(String)
    nome_arquivo: Mapped[str] = mapped_column(String)
    # [{"item": "1", "codigo": "CF115181", "quantidade": 1.0}, ...]
    itens: Mapped[list[dict]] = mapped_column(JSON)
    enviado_em: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
