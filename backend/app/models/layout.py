"""
Model persistido da posicao do carimbo escolhida manualmente pelo usuario.

Guarda apenas a caixa (posicao + tamanho, relativos a pagina, 0.0-1.0) -
o conteudo do carimbo em si (campos, fonte, etc.) e responsabilidade de
app/stamp/schema.py. Um layout por desenho, por enquanto (sem historico
de versoes; salvar de novo substitui o anterior).
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Layout(Base):
    __tablename__ = "layouts"

    id: Mapped[int] = mapped_column(primary_key=True)
    desenho_id: Mapped[int] = mapped_column(ForeignKey("desenhos.id"), unique=True, index=True)
    pagina: Mapped[int] = mapped_column(default=1)
    x: Mapped[float]
    y: Mapped[float]
    largura: Mapped[float]
    altura: Mapped[float]
    # Graus, sentido horario (convencao do usuario, igual Excel/
    # PowerPoint), em torno do centro da caixa (0 = sem rotacao).
    # Independente de x/y/largura/altura, que continuam descrevendo a
    # caixa "antes" de girar.
    rotacao: Mapped[float] = mapped_column(default=0.0)
    # Alinhamento horizontal do CONTEUDO do carimbo dentro da caixa
    # ("esquerda" | "centro" | "direita", igual Word) - independente da
    # posicao/tamanho da caixa em si. "esquerda" e o padrao porque era o
    # comportamento antes desse campo existir (bloco de campos colado na
    # parede esquerda) - manter esse default preserva a aparencia dos
    # carimbos ja gravados antes dessa funcionalidade.
    alinhamento: Mapped[str] = mapped_column(String, default="esquerda")
    # Se True, pinta o interior da caixa de branco solido antes de
    # escrever os campos, cobrindo o que estiver do desenho original ali
    # embaixo - util pra reaproveitar uma area com informacao irrelevante
    # (ex: uma legenda antiga). False (padrao) mantem o comportamento
    # historico: caixa transparente, so a borda tracejada e desenhada.
    fundo_branco: Mapped[bool] = mapped_column(default=False)
    # Posicao da legenda "Impresso em" - "automatico" ou uma das 4
    # paredes x dentro/fora, ver POSICOES_RODAPE em
    # app/services/pdf/pdf_writer.py (ex: "cima_fora"). "automatico"
    # (padrao, preserva o comportamento historico) deixa o backend
    # escolher a parede oposta ao alinhamento do conteudo, por dentro se
    # couber senao por fora - as demais posicoes sao fixas, escolhidas
    # pelo usuario navegando com "Anterior"/"Proximo" no ViewerPage.
    posicao_rodape: Mapped[str] = mapped_column(String, default="automatico")
    # Rotacao do DESENHO inteiro (nao do carimbo) - 0/90/180/270, sentido
    # horario, igual "Girar" do Editor de Fotos do Windows. Aplicada como
    # transformacao base (view no frontend + `page.set_rotation` na
    # gravacao, ANTES de recortes/carimbo/marcacoes), pra corrigir
    # desenhos que vem em retrato com o conteudo deitado (ou vice-versa).
    # 0 (padrao) preserva os carimbos ja gravados.
    rotacao_desenho: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
