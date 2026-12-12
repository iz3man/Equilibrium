"""Added CEC input selection actions

Revision ID: e6a9c4d1b7f2
Revises: d4f2b8e1a6c3
Create Date: 2026-12-12 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e6a9c4d1b7f2'
down_revision: Union[str, Sequence[str], None] = 'd4f2b8e1a6c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD = ('VOLUME_UP', 'VOLUME_DOWN', 'MUTE', 'POWER_ON', 'STANDBY', 'SYSTEM_AUDIO_ON', 'USER_CONTROL',
       'SET_STREAM_PATH', 'RAW')
NEW = OLD + ('SELECT_AV_INPUT', 'SELECT_AUDIO_INPUT')


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('command', schema=None) as batch_op:
        batch_op.alter_column('cec_action',
               existing_type=sa.Enum(*OLD, name='cecaction'),
               type_=sa.Enum(*NEW, name='cecaction'),
               existing_nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('command', schema=None) as batch_op:
        batch_op.alter_column('cec_action',
               existing_type=sa.Enum(*NEW, name='cecaction'),
               type_=sa.Enum(*OLD, name='cecaction'),
               existing_nullable=True)
