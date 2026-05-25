"""Add feedback table for in-app 👍/👎 + comment on assistant messages.

Revision ID: 121
Revises: 120

Quant-beta issue 0005. One row per (message_id, user_id), upserted from
POST /api/v1/feedback. Denormalized search_space_id (= "workspace") so the
reviewer GET endpoint can filter by workspace without joining through
messages → threads.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM, UUID

from alembic import op

revision: str = "121"
down_revision: str | None = "120"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEEDBACK_RATING_VALUES = ("UP", "DOWN")


def upgrade() -> None:
    connection = op.get_bind()

    connection.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'feedbackrating') THEN
                    CREATE TYPE feedbackrating AS ENUM ('UP', 'DOWN');
                END IF;
            END
            $$;
            """
        )
    )

    result = connection.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'feedback')"
        )
    )
    if result.scalar():
        return

    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("search_space_id", sa.Integer(), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column(
            "rating",
            PG_ENUM(*FEEDBACK_RATING_VALUES, name="feedbackrating", create_type=False),
            nullable=False,
        ),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["message_id"], ["new_chat_messages.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["search_space_id"], ["searchspaces.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("message_id", "user_id", name="uq_feedback_message_user"),
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_feedback_message_id ON feedback (message_id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_feedback_search_space_id "
        "ON feedback (search_space_id)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_feedback_user_id ON feedback (user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_feedback_created_at ON feedback (created_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_feedback_created_at")
    op.execute("DROP INDEX IF EXISTS ix_feedback_user_id")
    op.execute("DROP INDEX IF EXISTS ix_feedback_search_space_id")
    op.execute("DROP INDEX IF EXISTS ix_feedback_message_id")
    op.execute("DROP TABLE IF EXISTS feedback")
    op.execute("DROP TYPE IF EXISTS feedbackrating")
