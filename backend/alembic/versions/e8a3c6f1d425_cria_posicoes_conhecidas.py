"""cria posicoes_conhecidas (historico de carimbos do site antigo)

Revision ID: e8a3c6f1d425
Revises: d7e2b5a9c310
Create Date: 2026-11-19 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e8a3c6f1d425"
down_revision: Union[str, Sequence[str], None] = "d7e2b5a9c310"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "posicoes_conhecidas",
        sa.Column("codigo_interno", sa.String(), nullable=False),
        sa.Column("pagina", sa.Integer(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("largura", sa.Float(), nullable=False),
        sa.Column("altura", sa.Float(), nullable=False),
        sa.Column("rotacao", sa.Float(), nullable=False),
        sa.Column("rotacao_desenho", sa.Integer(), nullable=False),
        sa.Column("alinhamento", sa.String(), nullable=False),
        sa.Column("fundo_branco", sa.Boolean(), nullable=False),
        sa.Column("posicao_rodape", sa.String(), nullable=False),
        sa.Column("origem", sa.String(), nullable=False),
        sa.Column("carimbado_em", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("codigo_interno"),
    )
    # Igual as demais tabelas do Supabase: sem RLS, a chave publica (anon)
    # leria a tabela pela API REST. O backend conecta como dono e nao e
    # afetado.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE posicoes_conhecidas ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("posicoes_conhecidas")
