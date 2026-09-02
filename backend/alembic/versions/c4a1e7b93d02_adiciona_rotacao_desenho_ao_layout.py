"""adiciona rotacao_desenho ao layout

Revision ID: c4a1e7b93d02
Revises: fe7c62eef017
Create Date: 2026-09-01 16:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4a1e7b93d02"
down_revision: Union[str, Sequence[str], None] = "fe7c62eef017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Rotacao do desenho inteiro (0/90/180/270) - "Girar" estilo Editor
    de Fotos do Windows. server_default 0 preenche os layouts existentes,
    preservando os carimbos ja gravados."""
    op.add_column(
        "layouts",
        sa.Column("rotacao_desenho", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("layouts", "rotacao_desenho")
