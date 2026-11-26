"""
Model persistido de um desenho tecnico apos o matching Excel x PDF.

Uma linha por (`codigo_interno`, `pedido`) - o mesmo desenho pode ser
reutilizado em pedidos diferentes na pratica real do cliente (o mesmo
molde/ferramenta atende mais de uma ordem de servico), entao o codigo
sozinho nao identifica um desenho de forma unica. Reprocessar (novo
upload + matching) faz upsert por (codigo_interno, pedido) (ver endpoint
/desenhos/processar), preservando o id - e portanto o Layout e o status
de gravacao - de quem continua aparecendo na planilha.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Desenho(Base):
    __tablename__ = "desenhos"
    # O item entra na chave: o mesmo codigo aparece em itens diferentes
    # do mesmo pedido (ver migracao d7e2b5a9c310).
    __table_args__ = (
        UniqueConstraint("codigo_interno", "pedido", "item", name="uq_desenho_codigo_pedido_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_interno: Mapped[str] = mapped_column(String, index=True)
    # "desenho" (padrao) = matriz com desenho tecnico do cliente, casado
    # com um PDF enviado. "bucha" = bucha/blank sem desenho, cuja ficha
    # de producao e GERADA pelo sistema (ver app/ficha e
    # app/services/ficha) e ja nasce carimbada. O discriminador muda dois
    # comportamentos: /processar nunca sobrescreve o PDF/ficha de uma
    # bucha (so atualiza rastreabilidade), e a bucha tem uma tela de
    # edicao de especificacao propria.
    tipo: Mapped[str] = mapped_column(String, default="desenho", server_default="desenho")
    pedido: Mapped[str | None] = mapped_column(String, nullable=True)
    item: Mapped[str | None] = mapped_column(String, nullable=True)
    os: Mapped[str | None] = mapped_column(String, nullable=True)
    quantidade: Mapped[float | None] = mapped_column(Float, nullable=True)
    cliente: Mapped[str | None] = mapped_column(String, nullable=True)
    entrega: Mapped[str | None] = mapped_column(String, nullable=True)
    nome_arquivo_pdf: Mapped[str | None] = mapped_column(String, nullable=True)
    encontrado: Mapped[bool] = mapped_column(default=False)
    carimbado: Mapped[bool] = mapped_column(default=False)
    # Quando o carimbo foi gravado (None enquanto carimbado=False). Separado
    # de `criado_em` porque um desenho pode ser processado bem antes de ser
    # carimbado - e a aba "carimbados recentes" (janela de 7 dias) precisa
    # da data da gravacao em si, nao da data em que o registro apareceu.
    carimbado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Impressao em lote e uma etapa separada da gravacao do carimbo: quem
    # imprime pode ser uma pessoa diferente de quem carimba. `impresso`
    # marca que o pacote (agrupado por cor) ja foi de fato impresso -
    # setado so por uma acao explicita separada de "Imprimir" (ver
    # /desenhos/concluir-impressao), nunca automaticamente ao abrir a
    # caixa de dialogo de impressao do navegador, que nao garante que a
    # impressora funcionou.
    impresso: Mapped[bool] = mapped_column(default=False)
    impresso_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Espelha carimbado/carimbado_em, mas para a gravacao de marcacoes
    # (grifo/rabisco) - acao separada de "Gravar carimbo" (ver
    # /desenhos/{id}/gravar-marcacoes). Fica independente de `carimbado`
    # porque o usuario pode gravar so marcacoes sem nunca ter gravado o
    # carimbo (ou vice-versa); serve tambem pra liberar a visualizacao do
    # PDF gerado (/pdf-gerado) mesmo sem carimbo.
    marcacoes_gravadas: Mapped[bool] = mapped_column(default=False)
    marcacoes_gravadas_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Preenchido quando uma planilha nova muda um dado que aparece no
    # carimbo (ex: data de entrega) de um desenho JA carimbado: o PDF e o
    # papel impresso ficaram desatualizados, entao ele volta para a fila com
    # o motivo a mostra ("entrega: 03/12/26 -> 10/12/26"). Limpo ao gravar.
    motivo_recarimbo: Mapped[str | None] = mapped_column(String, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
