"""pedidos do cliente e itens de industrializacao do relatorio

Revision ID: f2b7d4e9a601
Revises: e8a3c6f1d425
Create Date: 2026-11-23 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f2b7d4e9a601"
down_revision: Union[str, Sequence[str], None] = "e8a3c6f1d425"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "itens_industrializacao",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo_interno", sa.String(), nullable=False),
        sa.Column("pedido", sa.String(), nullable=True),
        sa.Column("item", sa.String(), nullable=True),
        sa.Column("quantidade", sa.Float(), nullable=True),
        sa.Column("cliente", sa.String(), nullable=True),
        sa.Column("recebido_em", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo_interno", "pedido", "item", name="uq_item_industrializacao"),
    )
    op.create_index("ix_itens_industrializacao_codigo_interno", "itens_industrializacao", ["codigo_interno"])
    op.create_index("ix_itens_industrializacao_pedido", "itens_industrializacao", ["pedido"])

    op.create_table(
        "pedidos_cliente",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(), nullable=False),
        sa.Column("cliente", sa.String(), nullable=False),
        sa.Column("nome_arquivo", sa.String(), nullable=False),
        sa.Column("itens", sa.JSON(), nullable=False),
        sa.Column("enviado_em", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pedidos_cliente_numero", "pedidos_cliente", ["numero"], unique=True)

    # Igual as demais tabelas do Supabase (ver e8a3c6f1d425).
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE itens_industrializacao ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE pedidos_cliente ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_pedidos_cliente_numero", table_name="pedidos_cliente")
    op.drop_table("pedidos_cliente")
    op.drop_index("ix_itens_industrializacao_pedido", table_name="itens_industrializacao")
    op.drop_index("ix_itens_industrializacao_codigo_interno", table_name="itens_industrializacao")
    op.drop_table("itens_industrializacao")
