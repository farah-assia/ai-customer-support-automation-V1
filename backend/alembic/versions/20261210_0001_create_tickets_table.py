"""Create tickets table.

Revision ID: 20261210_0001
Revises:
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261210_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the tickets table and indexes."""
    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=False),
        sa.Column("customer_name", sa.String(length=255), nullable=False),
        sa.Column("customer_email", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("intent", sa.String(length=255), nullable=True),
        sa.Column("urgency", sa.String(length=32), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("extracted_entities", sa.JSON(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=True),
        sa.Column("suggested_reply", sa.Text(), nullable=True),
        sa.Column("processing_status", sa.String(length=64), nullable=False),
        sa.Column("human_review", sa.Boolean(), nullable=False),
        sa.Column("review_status", sa.String(length=64), nullable=False),
        sa.Column("final_reply", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.String(length=255), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_by", sa.String(length=255), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tickets_id"), "tickets", ["id"], unique=False)
    op.create_index(
        op.f("ix_tickets_customer_id"), "tickets", ["customer_id"], unique=False
    )
    op.create_index(
        op.f("ix_tickets_customer_email"), "tickets", ["customer_email"], unique=False
    )
    op.create_index(
        op.f("ix_tickets_processing_status"),
        "tickets",
        ["processing_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tickets_review_status"), "tickets", ["review_status"], unique=False
    )


def downgrade() -> None:
    """Drop the tickets table and indexes."""
    op.drop_index(op.f("ix_tickets_review_status"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_processing_status"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_customer_email"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_customer_id"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_id"), table_name="tickets")
    op.drop_table("tickets")
