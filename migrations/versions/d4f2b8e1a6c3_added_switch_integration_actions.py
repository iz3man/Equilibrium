"""Added turn_on/turn_off/toggle integration actions

Revision ID: d4f2b8e1a6c3
Revises: c3e1a7d2f9b4
Create Date: 2026-12-12 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4f2b8e1a6c3'
down_revision: Union[str, Sequence[str], None] = 'c3e1a7d2f9b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD = ('TOGGLE_LIGHT', 'BRIGHTNESS_UP', 'BRIGHTNESS_DOWN')
NEW = OLD + ('TURN_ON', 'TURN_OFF', 'TOGGLE')


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('command', schema=None) as batch_op:
        batch_op.alter_column('integration_action',
               existing_type=sa.Enum(*OLD, name='integrationaction'),
               type_=sa.Enum(*NEW, name='integrationaction'),
               existing_nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('command', schema=None) as batch_op:
        batch_op.alter_column('integration_action',
               existing_type=sa.Enum(*NEW, name='integrationaction'),
               type_=sa.Enum(*OLD, name='integrationaction'),
               existing_nullable=True)
