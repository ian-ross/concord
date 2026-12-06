"""add scene lists

Revision ID: 9177410b2e7e
Revises: 3a9c7d727a5d
Create Date: 2026-12-05

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "9177410b2e7e"
down_revision: str | Sequence[str] | None = "3a9c7d727a5d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


platform = sa.Enum(
    "GOES_19",
    "GOES_18",
    "NOAA_20",
    "NOAA_21",
    "SUOMI_NPP",
    "GMN_CAMERA",
    "OTHER_CAMERA",
    name="platform",
)
sensor = sa.Enum("ABI", "VIIRS", "CAMERA", name="sensor")
region = sa.Enum("CONUS", name="region")


def upgrade() -> None:
    """Upgrade schema."""
    platform.create(op.get_bind())
    sensor.create(op.get_bind())
    region.create(op.get_bind())

    op.create_table(
        "scene_lists",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "platform",
            postgresql.ENUM(
                "GOES_19",
                "GOES_18",
                "NOAA_20",
                "NOAA_21",
                "SUOMI_NPP",
                "GMN_CAMERA",
                "OTHER_CAMERA",
                name="platform",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "sensor",
            postgresql.ENUM(
                "ABI",
                "VIIRS",
                "CAMERA",
                name="sensor",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "region",
            postgresql.ENUM(
                "CONUS",
                name="region",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("scene_times", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("scene_lists")
    region.drop(op.get_bind())
    sensor.drop(op.get_bind())
    platform.drop(op.get_bind())
