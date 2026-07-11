"""
Model persistido de um desenho tecnico apos o matching Excel x PDF.

Uma linha por `codigo_interno`. Reprocessar (novo upload + matching) faz
upsert por codigo_interno (ver endpoint /desenhos/processar), preservando
o id - e portanto o Layout e o status de gravacao - de quem continua
aparecendo na planilha.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Desenho(Base):
    __tablename__ = "desenhos"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_interno: Mapped[str] = mapped_column(String, unique=True, index=True)
    pedido: Mapped[str | None] = mapped_column(String, nullable=True)
    item: Mapped[str | None] = mapped_column(String, nullable=True)
    op: Mapped[str | None] = mapped_column(String, nullable=True)
    quantidade: Mapped[float | None] = mapped_column(Float, nullable=True)
    cliente: Mapped[str | None] = mapped_column(String, nullable=True)
    entrega: Mapped[str | None] = mapped_column(String, nullable=True)
    nome_arquivo_pdf: Mapped[str | None] = mapped_column(String, nullable=True)
    encontrado: Mapped[bool] = mapped_column(default=False)
    carimbado: Mapped[bool] = mapped_column(default=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
