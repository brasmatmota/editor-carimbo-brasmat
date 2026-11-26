"""motivo_recarimbo no desenho

Revision ID: a4c9e2f7b813
Revises: f2b7d4e9a601
Create Date: 2026-11-26 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a4c9e2f7b813"
down_revision: Union[str, Sequence[str], None] = "f2b7d4e9a601"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("desenhos", sa.Column("motivo_recarimbo", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("desenhos", "motivo_recarimbo")
