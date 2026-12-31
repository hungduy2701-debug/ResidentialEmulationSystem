"""Store automatic evaluation grade and decision details.

Revision ID: 30bd76a19f45
Revises: 81c3b52ad741
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = "30bd76a19f45"
down_revision = "81c3b52ad741"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("evaluation_forms", schema=None) as batch_op:
        batch_op.add_column(sa.Column("award_grade", sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column("grading_note", sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table("evaluation_forms", schema=None) as batch_op:
        batch_op.drop_column("grading_note")
        batch_op.drop_column("award_grade")
