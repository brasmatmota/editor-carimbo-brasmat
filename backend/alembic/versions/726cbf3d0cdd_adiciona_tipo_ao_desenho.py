"""adiciona tipo ao desenho

Revision ID: 726cbf3d0cdd
Revises: b029ceb26da5
Create Date: 2026-09-01 08:42:28.137109

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '726cbf3d0cdd'
down_revision: Union[str, Sequence[str], None] = 'b029ceb26da5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Discrimina desenho tecnico (padrao) x bucha/blank (ficha gerada
    pelo sistema). server_default preenche as linhas ja existentes."""
    op.add_column(
        "desenhos",
        sa.Column("tipo", sa.String(), nullable=False, server_default="desenho"),
    )


def downgrade() -> None:
    op.drop_column("desenhos", "tipo")
