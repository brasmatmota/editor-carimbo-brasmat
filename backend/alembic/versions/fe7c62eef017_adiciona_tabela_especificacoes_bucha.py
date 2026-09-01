"""adiciona tabela especificacoes_bucha

Revision ID: fe7c62eef017
Revises: 726cbf3d0cdd
Create Date: 2026-09-01 08:42:30.721150

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fe7c62eef017'
down_revision: Union[str, Sequence[str], None] = '726cbf3d0cdd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Especificacao de engenharia de uma bucha/blank (um-para-um com
    desenhos, so quando tipo='bucha'). Ver app/models/especificacao_bucha.py.
    Sem ondelete=CASCADE - o delete apaga as dependencias explicitamente,
    igual Layout/Marcacao/Recorte."""
    op.create_table(
        "especificacoes_bucha",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("desenho_id", sa.Integer(), nullable=False),
        sa.Column("descricao_cliente", sa.Text(), nullable=False),
        sa.Column("grade", sa.String(), nullable=False),
        sa.Column("acabamento", sa.String(), nullable=False),
        sa.Column("medidas_base", sa.String(), nullable=False),
        sa.Column("diametro_externo", sa.Float(), nullable=False),
        sa.Column("diametro_interno", sa.Float(), nullable=False),
        sa.Column("comprimento", sa.Float(), nullable=False),
        sa.Column("pedido_pdf_nome", sa.String(), nullable=True),
        sa.Column("observacoes", sa.Text(), nullable=True),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["desenho_id"], ["desenhos.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_especificacoes_bucha_desenho_id"),
        "especificacoes_bucha",
        ["desenho_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_especificacoes_bucha_desenho_id"), table_name="especificacoes_bucha")
    op.drop_table("especificacoes_bucha")
