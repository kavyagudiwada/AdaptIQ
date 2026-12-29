"""store delivery language on tutor sessions for multilingual history + TTS

Revision ID: d4e9b1c6a8f2
Revises: c3d8a2f5b7e9
Create Date: 2026-12-29 12:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4e9b1c6a8f2"
down_revision: Union[str, None] = "c3d8a2f5b7e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tutor_sessions",
        sa.Column(
            "language",
            sa.String(length=10),
            server_default="en-IN",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("tutor_sessions", "language")
