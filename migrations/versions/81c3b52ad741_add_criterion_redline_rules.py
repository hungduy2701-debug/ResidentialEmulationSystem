"""Add red-line assessment fields to criteria and evaluation details.

Revision ID: 81c3b52ad741
Revises: 4e18ab70c912
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = "81c3b52ad741"
down_revision = "4e18ab70c912"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("criteria", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "evaluation_rule",
                sa.String(length=30),
                server_default="none",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("threshold_value", sa.Numeric(precision=5, scale=2), nullable=True)
        )

    with op.batch_alter_table("evaluation_details", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "actual_percentage",
                sa.Numeric(precision=5, scale=2),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "critical_violation",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )


def downgrade():
    with op.batch_alter_table("evaluation_details", schema=None) as batch_op:
        batch_op.drop_column("critical_violation")
        batch_op.drop_column("actual_percentage")

    with op.batch_alter_table("criteria", schema=None) as batch_op:
        batch_op.drop_column("threshold_value")
        batch_op.drop_column("evaluation_rule")
