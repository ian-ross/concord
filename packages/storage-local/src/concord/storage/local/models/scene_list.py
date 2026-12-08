from datetime import date

from concord.enums import Platform, Region, Sensor
from concord.time import TimeList
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped

from .base import Base, intpk
from .versions import VersionMixin


class SceneList(VersionMixin, Base):
    """Database model representing a list of scenes."""

    __tablename__ = 'scene_lists'
    __table_args__ = (
        UniqueConstraint('platform', 'sensor', 'region', 'day', name='uq_scene_lists'),
    )

    id: Mapped[intpk]
    platform: Mapped[Platform]
    sensor: Mapped[Sensor]
    region: Mapped[Region]
    day: Mapped[date]
    scene_times: Mapped[TimeList]
