"""add deepseek api key

Revision ID: 9c7d2e4f1a6b
Revises: a32fee4b77ce
Create Date: 2026-12-27 18:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9c7d2e4f1a6b'
down_revision = 'a32fee4b77ce'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('deepseek_api_key', sa.String(length=255), nullable=True)
        )


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('deepseek_api_key')
