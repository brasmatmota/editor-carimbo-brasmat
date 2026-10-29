"""
Model persistido de um recorte manual: copia (ou move) uma area
retangular do desenho original para outro lugar da mesma pagina - como
um "print e cola" (ex: mover um texto "Retificado" que atrapalha pra
abrir espaco para o carimbo).

Um-para-muitos por Desenho (mesma relacao de Marcacao) - varios recortes
podem existir no mesmo desenho. Guardamos as coordenadas (nao a imagem
recortada em si): a "foto" da area de origem so e tirada de verdade na
hora de gravar (ver services/pdf/pdf_writer.py::aplicar_recortes), a
partir do PDF original - assim um recorte nunca fica desatualizado se o
usuario reenviar/corrigir o PDF original antes de gravar.
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Recorte(Base):
    __tablename__ = "recortes"

    id: Mapped[int] = mapped_column(primary_key=True)
    desenho_id: Mapped[int] = mapped_column(ForeignKey("desenhos.id"), index=True)
    pagina: Mapped[int] = mapped_column(Integer, default=1)

    # Retangulo de origem, relativo a pagina (0.0-1.0) - mesma convencao
    # de Layout/Marcacao.
    origem_x: Mapped[float] = mapped_column(Float)
    origem_y: Mapped[float] = mapped_column(Float)
    origem_largura: Mapped[float] = mapped_column(Float)
    origem_altura: Mapped[float] = mapped_column(Float)

    # So o canto superior esquerdo do destino - o recorte colado mantem
    # o mesmo tamanho da origem (mover, nao redimensionar; redimensionar
    # o conteudo copiado pode ser uma evolucao futura, nao pedida ainda).
    destino_x: Mapped[float] = mapped_column(Float)
    destino_y: Mapped[float] = mapped_column(Float)

    # True = "Recortar" (a area de origem fica em branco depois de
    # colada no destino, tipo Ctrl+X); False = "Copiar" (origem
    # permanece intacta, tipo Ctrl+C). Decisao do Vinicius, 2026-08-21:
    # expor como duas ferramentas distintas na interface, nao uma
    # checkbox - este campo e so o dado por baixo das duas.
    apagar_origem: Mapped[bool] = mapped_column(Boolean, default=False)

    criado_em: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
