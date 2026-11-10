"""chave do desenho inclui o item do pedido

Revision ID: d7e2b5a9c310
Revises: c4a1e7b93d02
Create Date: 2026-11-10 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "d7e2b5a9c310"
down_revision: Union[str, Sequence[str], None] = "c4a1e7b93d02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """O mesmo codigo pode aparecer em itens diferentes do mesmo pedido
    (ex: CF086974 V nos itens 11 e 15 do pedido 2616295, planilha de
    2026-11-10) - com a chave so em (codigo, pedido) a planilha inteira
    era recusada. A chave nova e mais ampla que a antiga, entao nenhum
    dado existente pode viola-la."""
    op.drop_constraint("uq_desenho_codigo_pedido", "desenhos", type_="unique")
    op.create_unique_constraint(
        "uq_desenho_codigo_pedido_item", "desenhos", ["codigo_interno", "pedido", "item"]
    )


def downgrade() -> None:
    # Falha se ja existirem desenhos com o mesmo codigo em itens diferentes
    # do mesmo pedido - nesse caso, apagar um deles antes de voltar.
    op.drop_constraint("uq_desenho_codigo_pedido_item", "desenhos", type_="unique")
    op.create_unique_constraint("uq_desenho_codigo_pedido", "desenhos", ["codigo_interno", "pedido"])
