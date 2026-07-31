"""Add type to templates

Revision ID: a3c1f8d2b9e4
Revises: f0914d9b0a9b
Create Date: 2026-04-27 05:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a3c1f8d2b9e4"
down_revision: Union[str, None] = "f0914d9b0a9b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("templates", sa.Column("type", sa.Integer(), nullable=False, server_default="1"))
    op.create_check_constraint("ck_templates_type_1_or_2", "templates", "type IN (1, 2)")
    op.alter_column("templates", "type", server_default=None)


def downgrade() -> None:
    op.drop_constraint("ck_templates_type_1_or_2", "templates", type_="check")
    op.drop_column("templates", "type")
