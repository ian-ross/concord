from __future__ import annotations

from datetime import date

from concord import products
from concord.enums import Platform, Region, Sensor
from concord.time import TimeList
from sqlalchemy import Select, UniqueConstraint, select
from sqlalchemy.orm import Mapped, selectinload

from .base import intpk
from .data_product import DataProduct
from .versions import VersionSet


class SceneList(DataProduct[products.SceneList]):
    """Database model representing a list of scenes from a satellite sensor or
    camera.
    """

    __tablename__ = 'scene_lists'
    __table_args__ = (
        UniqueConstraint(
            'platform', 'sensor', 'region', 'day',
            name='uq_scene_lists'
        ),
    )

    id: Mapped[intpk]
    platform: Mapped[Platform]
    sensor: Mapped[Sensor]
    region: Mapped[Region]
    day: Mapped[date]
    scene_times: Mapped[TimeList]

    def to_data_product(self) -> products.SceneList:
        """Convert this database row to a scene list data product."""
        return products.SceneList(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            day=self.day,
            scene_times=self.scene_times,
            versions=self.versions,
        )

    @classmethod
    def from_data_product(cls, data_product: products.SceneList, versions: VersionSet) -> SceneList:
        """Create a database row from the given data product."""
        return SceneList(
            platform=data_product.platform,
            sensor=data_product.sensor,
            region=data_product.region,
            day=data_product.day,
            scene_times=data_product.scene_times,
            version_set=versions,
        )

    @classmethod
    def find(cls, data_product: products.SceneList) -> Select[SceneList]:
        """Find the database row corresponding to the given scene list data product."""
        return cls.get(
            platform=data_product.platform,
            sensor=data_product.sensor,
            region=data_product.region,
            day=data_product.day,
        )

    @classmethod
    def get(
        cls,
        *,
        platform: Platform,
        sensor: Sensor,
        region: Region,
        day: date,
    ) -> Select[SceneList]:
        """Return a SQLAlchemy select statement to retrieve a scene list for
        the given parameters."""
        statement = (
            select(SceneList)
            .where(
                SceneList.platform == platform,
                SceneList.sensor == sensor,
                SceneList.region == region,
                SceneList.day == day,
            )
            .options(
                selectinload(SceneList.version_set)
                .selectinload(VersionSet.versions)
            )
        )
        return statement

    @classmethod
    def available_days(
        cls,
        start: date | None = None,
        end: date | None = None,
        *,
        platform: Platform,
        sensor: Sensor,
        region: Region,
    ) -> Select[date]:
        """Return a SQLAlchemy select statement to retrieve the days for which
        scene lists are available for the given parameters."""
        conditions = [
            SceneList.platform == platform,
            SceneList.sensor == sensor,
            SceneList.region == region,
        ]
        if start is not None:
            conditions.append(SceneList.day >= start)
        if end is not None:
            conditions.append(SceneList.day <= end)
        statement = (
            select(SceneList.day)
            .where(*conditions)
            .distinct()
            .order_by(SceneList.day)
        )
        return statement
