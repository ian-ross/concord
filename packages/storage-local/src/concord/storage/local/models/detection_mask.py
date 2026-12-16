from __future__ import annotations

from datetime import datetime

import concord.products as products
from concord.enums import Platform, Region, Sensor
from sqlalchemy import Select, select
from sqlalchemy.orm import Mapped, selectinload

from .base import intpk
from .data_product import DataProduct
from .versions import VersionSet


class DetectionMask(DataProduct[products.DetectionMask]):
    """Database model representing a contrail detection mask. The database
    model contains only the metadata for the detection mask. The mask data
    itself is stored in an associated file."""

    __tablename__ = 'detection_masks'

    id: Mapped[intpk]
    platform: Mapped[Platform]
    sensor: Mapped[Sensor]
    region: Mapped[Region]
    area_info: Mapped[products.AreaInfo | None]
    scene_time: Mapped[datetime]

    def to_data_product(self) -> products.DetectionMask:
        """Convert this database row to a detection mask data product."""
        return products.DetectionMask(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            area_info=self.area_info,
            scene_time=self.scene_time,
            versions=self.versions,
        )

    @classmethod
    def find(cls, data_product: products.DetectionMask) -> Select[DetectionMask]:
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
    ) -> Select[DetectionMask]:
        """Return a SQLAlchemy select statement to find the composite with the
        given parameters."""
        return (
            select(DetectionMask)
            .where(
                DetectionMask.platform == platform,
                DetectionMask.sensor == sensor,
                DetectionMask.region == region,
                DetectionMask.scene_time == scene_time,
            )
            .options(
                selectinload(DetectionMask.version_set)
                .selectinload(VersionSet.versions)
            )
        )
