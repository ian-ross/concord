from __future__ import annotations

from datetime import datetime

import concord.products as products
from concord.enums import Platform, Sensor
from sqlalchemy import Select, select
from sqlalchemy.orm import Mapped, selectinload

from .base import intpk
from .data_product import DataProduct
from .versions import VersionSet


class Composite(DataProduct[products.Composite]):
    """Database model representing a satellite composite image."""

    __tablename__ = 'composites'

    id: Mapped[intpk]
    platform: Mapped[Platform]
    sensor: Mapped[Sensor]
    scene_time: Mapped[datetime]
    composite_name: Mapped[str]

    def to_data_product(self) -> products.Composite:
        """Convert this database row to a composite data product."""
        return products.Composite(
            platform=self.platform,
            sensor=self.sensor,
            scene_time=self.scene_time,
            composite_name=self.composite_name,
            versions=self.versions,
        )

    @classmethod
    def for_data_product(cls, data_product: products.Composite) -> Select[Composite]:
        """Find the database row corresponding to the given composite data product."""
        return cls.get(
            platform=data_product.platform,
            sensor=data_product.sensor,
            scene_time=data_product.scene_time,
            composite_name=data_product.composite_name,
        )

    @classmethod
    def find(cls, data_product: products.Composite) -> Select[Composite]:
        """Find the database row corresponding to the given composite data product."""
        return cls.get(
            platform=data_product.platform,
            sensor=data_product.sensor,
            scene_time=data_product.scene_time,
            composite_name=data_product.composite_name,
        )

    @classmethod
    def get(
        cls,
        *,
        platform: Platform,
        sensor: Sensor,
        scene_time: datetime,
        composite_name: str,
    ) -> Select[Composite]:
        """Return a SQLAlchemy select statement to find the composite with the
        given parameters."""
        return (
            select(Composite)
            .where(
                Composite.platform == platform,
                Composite.sensor == sensor,
                Composite.scene_time == scene_time,
                Composite.composite_name == composite_name,
            )
            .options(
                selectinload(Composite.version_set)
                .selectinload(VersionSet.versions)
            )
        )
