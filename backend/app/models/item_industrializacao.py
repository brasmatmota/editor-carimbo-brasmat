"""
Linha de industrializacao do relatorio do ERP (codigo terminado em " I").

Nao entra na fila de carimbo (o carimbo e so para venda), mas precisa ficar
registrada: a conferencia com o pedido do cliente (services/pedido_cliente)
tem de saber que o item veio no relatorio, senao todo item de
industrializacao apareceria como "faltando".
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ItemIndustrializacao(Base):
    __tablename__ = "itens_industrializacao"
    # Mesma identidade da fila de desenhos (ver models/desenho.py).
    __table_args__ = (
        UniqueConstraint("codigo_interno", "pedido", "item", name="uq_item_industrializacao"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_interno: Mapped[str] = mapped_column(String, index=True)
    pedido: Mapped[str | None] = mapped_column(String, index=True)
    item: Mapped[str | None] = mapped_column(String)
    quantidade: Mapped[float | None]
    cliente: Mapped[str | None] = mapped_column(String)
    recebido_em: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
