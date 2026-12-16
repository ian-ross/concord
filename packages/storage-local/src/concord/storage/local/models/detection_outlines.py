from __future__ import annotations

from datetime import datetime

import concord.products as products
from concord.enums import Platform, Region, Sensor
from sqlalchemy import Select, select
from sqlalchemy.orm import Mapped, selectinload

from .base import intpk
from .data_product import DataProduct
from .versions import VersionSet


class DetectionOutlines(DataProduct[products.DetectionOutlines]):
    """Database model representing contrail detection outlines. The database
    model contains only the metadata for the detection mask. The mask data
    itself is stored in an associated file."""

    __tablename__ = 'detection_outlines'

    id: Mapped[intpk]
    platform: Mapped[Platform]
    sensor: Mapped[Sensor]
    region: Mapped[Region]
    scene_time: Mapped[datetime]

    def to_data_product(self) -> products.DetectionOutlines:
        """Convert this database row to a detection outlines data product."""
        # TODO: Add outlines to the database model and return them here.
        return products.DetectionOutlines(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            scene_time=self.scene_time,
            versions=self.versions,
        )

    @classmethod
    def find(cls, data_product: products.DetectionOutlines) -> Select[DetectionOutlines]:
        """Find the database row corresponding to the given composite data product."""
        return cls.get(
            platform=data_product.platform,
            sensor=data_product.sensor,
            region=data_product.region,
            scene_time=data_product.scene_time,
        )

    @classmethod
    def get(
        cls,
        *,
        platform: Platform,
        sensor: Sensor,
        region: Region,
        scene_time: datetime,
    ) -> Select[DetectionOutlines]:
        """Return a SQLAlchemy select statement to find the composite with the
        given parameters."""
        return (
            select(DetectionOutlines)
            .where(
                DetectionOutlines.platform == platform,
                DetectionOutlines.sensor == sensor,
                DetectionOutlines.region == region,
                DetectionOutlines.scene_time == scene_time,
            )
            .options(
                selectinload(DetectionOutlines.version_set)
                .selectinload(VersionSet.versions)
            )
        )
