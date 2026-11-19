"""
Posicao de carimbo conhecida por codigo interno, vinda de fora deste banco.

Hoje: o historico do site antigo (Natan), importado uma vez por
scripts/importar_posicoes_natan.py. Serve so de SUGESTAO quando o codigo
ainda nao foi carimbado aqui - nunca e gravada no PDF sem o usuario
aprovar (ver sugerir_posicao_carimbo em endpoints/desenhos.py). Separada
de Layout de proposito: copiar os pedidos antigos inteiros poluiria a
fila, o Painel e o historico de impressos com centenas de itens velhos.
"""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PosicaoConhecida(Base):
    __tablename__ = "posicoes_conhecidas"

    codigo_interno: Mapped[str] = mapped_column(String, primary_key=True)
    # Mesmos campos e convencoes de Layout (ver models/layout.py).
    pagina: Mapped[int] = mapped_column(default=1)
    x: Mapped[float]
    y: Mapped[float]
    largura: Mapped[float]
    altura: Mapped[float]
    rotacao: Mapped[float] = mapped_column(default=0.0)
    rotacao_desenho: Mapped[int] = mapped_column(Integer, default=0)
    alinhamento: Mapped[str] = mapped_column(String, default="esquerda")
    fundo_branco: Mapped[bool] = mapped_column(default=False)
    posicao_rodape: Mapped[str] = mapped_column(String, default="automatico")
    # De onde veio (ex: "site-antigo") e quando foi carimbado la.
    origem: Mapped[str] = mapped_column(String)
    carimbado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
