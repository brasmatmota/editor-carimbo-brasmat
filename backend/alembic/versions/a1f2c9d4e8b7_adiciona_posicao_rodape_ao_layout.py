"""adiciona posicao_rodape ao layout

Revision ID: a1f2c9d4e8b7
Revises: e63928b3dc07
Create Date: 2026-08-13 18:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1f2c9d4e8b7'
down_revision: Union[str, Sequence[str], None] = 'e63928b3dc07'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default so para o backfill de linhas existentes - o padrao
    # "de verdade" (novas linhas) e o default="automatico" do Python no
    # model, que preserva o comportamento historico (escolha automatica
    # do lado oposto ao alinhamento do conteudo).
    op.add_column(
        'layouts', sa.Column('posicao_rodape', sa.String(), nullable=False, server_default='automatico')
    )
    op.alter_column('layouts', 'posicao_rodape', server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('layouts', 'posicao_rodape')
