from __future__ import annotations

from datetime import date

from concord.enums import Platform, Region, Sensor
from concord.products.scene_list import SceneList as SceneListProduct
from concord.time import TimeList
from sqlalchemy import Select, UniqueConstraint, select
from sqlalchemy.orm import Mapped, selectinload

from .base import Base, intpk
from .versions import VersionMixin, VersionSet


class SceneList(VersionMixin, Base):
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

    def to_data_product(self) -> SceneListProduct:
        """Convert this database row to a scene list data product."""
        return SceneListProduct(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            day=self.day,
            scene_times=self.scene_times,
            versions=self.versions,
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
