"""create processed_csv_files table

Revision ID: b6c7d8e9f012
Revises: efd204b0f6bf
Create Date: 2026-12-21

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6c7d8e9f012"
down_revision: Union[str, Sequence[str], None] = "efd204b0f6bf"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the processed CSV file ledger."""
    op.create_table(
        "processed_csv_files",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column(
            "imported_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "skipped_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("checksum", name="uq_processed_csv_files_checksum"),
    )


def downgrade() -> None:
    """Drop the processed CSV file ledger."""
    op.drop_table("processed_csv_files")
