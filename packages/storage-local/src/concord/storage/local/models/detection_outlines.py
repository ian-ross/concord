from __future__ import annotations

from datetime import datetime
from typing import cast

from concord import products
from concord.enums import Platform, Region, Sensor
from geoalchemy2.shape import from_shape, to_shape
from shapely import Polygon
from sqlalchemy import ForeignKey, Select, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload

from .base import Base, intpk, polygon
from .data_product import DataProduct
from .versions import VersionSet


class DetectionOutlines(DataProduct[products.DetectionOutlines]):
    """Database model for a collection of contrail detection outlines."""

    __tablename__ = 'detection_outlines'
    __table_args__ = (
        UniqueConstraint(
            'platform', 'sensor', 'region', 'scene_time',
            name='uq_detection_outlines',
        ),
    )

    id: Mapped[intpk]
    platform: Mapped[Platform]
    sensor: Mapped[Sensor]
    region: Mapped[Region]
    scene_time: Mapped[datetime]
    outlines: Mapped[list[DetectionOutline]] = relationship(
        back_populates='detection_outlines',
        cascade='all, delete-orphan',
        passive_deletes=True,
        lazy='selectin',
        order_by='DetectionOutline.component_id',
    )

    def to_data_product(self) -> products.DetectionOutlines:
        """Convert this database row to a detection outlines data product."""
        return products.DetectionOutlines(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            scene_time=self.scene_time,
            outlines=[outline.to_data_product() for outline in self.outlines],
            versions=self.versions,
        )

    @classmethod
    def from_data_product(
        cls, data_product: products.DetectionOutlines, versions: VersionSet
    ) -> DetectionOutlines:
        """Create a database row from the given detection outlines data product."""
        return DetectionOutlines(
            platform=data_product.platform,
            sensor=data_product.sensor,
            region=data_product.region,
            scene_time=data_product.scene_time,
            outlines=[
                DetectionOutline.from_data_product(outline)
                for outline in data_product.outlines
            ],
            version_set=versions,
        )

    @classmethod
    def find(
        cls, data_product: products.DetectionOutlines
    ) -> Select[DetectionOutlines]:
        """Find the database row corresponding to the given outlines product."""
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
        """Return a statement to find the outline collection with these parameters."""
        return (
            select(DetectionOutlines)
            .where(
                DetectionOutlines.platform == platform,
                DetectionOutlines.sensor == sensor,
                DetectionOutlines.region == region,
                DetectionOutlines.scene_time == scene_time,
            )
            .options(
                selectinload(DetectionOutlines.outlines),
                selectinload(DetectionOutlines.version_set).selectinload(
                    VersionSet.versions
                ),
            )
        )


class DetectionOutline(Base):
    """Database model for one outline in a detection outline collection."""

    __tablename__ = 'detection_outline_items'

    detection_outlines_id: Mapped[int] = mapped_column(
        ForeignKey('detection_outlines.id', ondelete='CASCADE'),
        primary_key=True,
    )
    component_id: Mapped[int] = mapped_column(primary_key=True)
    geometry: Mapped[polygon]
    detection_outlines: Mapped[DetectionOutlines] = relationship(
        back_populates='outlines'
    )

    @classmethod
    def from_data_product(
        cls,
        data_product: products.DetectionOutline,
    ) -> DetectionOutline:
        """Convert a detection outline data product to a database row."""
        return cls(
            component_id=data_product.component_id,
            geometry=from_shape(data_product.geometry, srid=4326),
        )

    def to_data_product(self) -> products.DetectionOutline:
        """Convert this database row to a detection outline data product."""
        return products.DetectionOutline(
            component_id=self.component_id,
            geometry=cast(Polygon, to_shape(self.geometry)),
        )
