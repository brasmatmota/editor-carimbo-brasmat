"""
Model persistido da especificacao de uma bucha/blank - o conteudo de
engenharia que a ficha de producao desenha.

Um-para-um com Desenho (`desenho_id` unico), so existe quando
`Desenho.tipo == "bucha"`. Os dados do PEDIDO (cliente, OS, quantidade,
entrega) NAO ficam aqui: vem do proprio Desenho, preenchidos pela
planilha do ERP, e entram na ficha por cima via carimbo - igual a um
desenho tecnico. Assim, reprocessar a planilha nunca deixa a ficha
desatualizada.

O dominio (enums, notas, geometria) fica em `app/ficha/schema.py`; aqui
guardamos os valores como texto/numero simples, mesma convencao dos
outros models (`Layout.alinhamento`, `Marcacao.tipo` sao strings).
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EspecificacaoBucha(Base):
    __tablename__ = "especificacoes_bucha"

    id: Mapped[int] = mapped_column(primary_key=True)
    desenho_id: Mapped[int] = mapped_column(ForeignKey("desenhos.id"), unique=True, index=True)

    # Descricao do item exatamente como veio no pedido do cliente - vai
    # impressa na ficha, literal.
    descricao_cliente: Mapped[str] = mapped_column(Text)
    grade: Mapped[str] = mapped_column(String, default="")

    # "bruto" | "blank" - ver app/ficha/schema.py::Acabamento
    acabamento: Mapped[str] = mapped_column(String)
    # "acabada" | "com_sobremetal" - o que os numeros informados pelo
    # cliente representam (ver MedidasBase). So relevante para "bruto";
    # "blank" e sempre "acabada".
    medidas_base: Mapped[str] = mapped_column(String, default="acabada")

    # Medida FINAL do cliente, em mm - exatamente como aparece cotada na
    # ficha. O sistema nunca calcula sobremetal (regra da producao).
    diametro_externo: Mapped[float] = mapped_column(Float)
    diametro_interno: Mapped[float] = mapped_column(Float)  # 0 = bucha macica
    comprimento: Mapped[float] = mapped_column(Float)

    # Nome do PDF de pedido do cliente que originou esta bucha, salvo no
    # storage (`pedidos_bucha/<nome>`) - referencia/rastreabilidade.
    pedido_pdf_nome: Mapped[str | None] = mapped_column(String, nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)

    criado_em: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
