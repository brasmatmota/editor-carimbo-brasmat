"""
Model persistido de uma marcacao manual (grifo ou rabisco) sobre um
desenho.

Ao contrario do Layout (uma caixa por desenho), aqui e um-para-muitos:
um desenho pode ter varias marcacoes, cada uma com seus proprios pontos.
Guardamos os pontos (nao pixels ja "queimados" num PDF) exatamente pelo
mesmo motivo do Layout usar coordenadas relativas - isso e o que permite
editar ou apagar uma marcacao depois de criada. Quem desenha de fato no
PDF e sempre app/services/pdf/pdf_writer.py (gravar_marcacoes), a partir
destes dados, nunca este model.
"""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Marcacao(Base):
    __tablename__ = "marcacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    desenho_id: Mapped[int] = mapped_column(ForeignKey("desenhos.id"), index=True)
    pagina: Mapped[int] = mapped_column(Integer, default=1)
    # "grifo" (reta, estilo marca-texto) ou "rabisco" (traco livre).
    tipo: Mapped[str] = mapped_column(String)
    # Lista de {"x": float, "y": float}, relativos a pagina (0.0-1.0) -
    # mesma convencao do Layout. Grifo sempre tem 2 pontos (reta); rabisco
    # tem um por posicao capturada durante o arraste do mouse.
    pontos: Mapped[list] = mapped_column(JSON)
    # Espessura do traco em pontos PDF (mesma unidade que fitz usa) -
    # o frontend converte do slider em pixels para pontos ao salvar, do
    # mesmo jeito que ja faz com o tamanho de fonte da previa do carimbo.
    espessura: Mapped[float] = mapped_column(Float, default=2.0)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
