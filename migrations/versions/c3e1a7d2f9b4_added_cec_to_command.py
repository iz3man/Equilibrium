"""Added HDMI-CEC commands

Revision ID: c3e1a7d2f9b4
Revises: 5ef0db836fdb
Create Date: 2026-12-12 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'c3e1a7d2f9b4'
down_revision: Union[str, Sequence[str], None] = '5ef0db836fdb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CEC_ACTIONS = ('VOLUME_UP', 'VOLUME_DOWN', 'MUTE', 'POWER_ON', 'STANDBY', 'SYSTEM_AUDIO_ON', 'USER_CONTROL',
               'SET_STREAM_PATH', 'RAW')


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('command', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cec_action', sa.Enum(*CEC_ACTIONS, name='cecaction'), nullable=True))
        batch_op.add_column(sa.Column('cec_target', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('cec_param', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.alter_column('type',
               existing_type=sa.Enum('IR', 'BLUETOOTH', 'NETWORK', 'SCRIPT', 'INTEGRATION', name='commandtype'),
               type_=sa.Enum('IR', 'BLUETOOTH', 'NETWORK', 'SCRIPT', 'INTEGRATION', 'CEC', name='commandtype'),
               existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('command', schema=None) as batch_op:
        batch_op.alter_column('type',
               existing_type=sa.Enum('IR', 'BLUETOOTH', 'NETWORK', 'SCRIPT', 'INTEGRATION', 'CEC', name='commandtype'),
               type_=sa.Enum('IR', 'BLUETOOTH', 'NETWORK', 'SCRIPT', 'INTEGRATION', name='commandtype'),
               existing_nullable=False)
        batch_op.drop_column('cec_param')
        batch_op.drop_column('cec_target')
        batch_op.drop_column('cec_action')
