from __future__ import annotations

from pydantic import BaseModel, ConfigDict, PositiveInt
from pyresample.geometry import AreaDefinition


class AreaInfo(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    area_id: str
    description: str
    proj_id: str | None
    projection: str  # WKT2
    width: PositiveInt
    height: PositiveInt
    area_extent: tuple[float, float, float, float]

    @classmethod
    def from_area(cls, area: AreaDefinition) -> AreaInfo:
        return cls(
            area_id=area.area_id,
            description=area.description,
            proj_id=area.proj_id,
            projection=area.crs.to_wkt(),
            width=area.width,
            height=area.height,
            area_extent=area.area_extent,
        )

    def to_area(self) -> AreaDefinition:
        return AreaDefinition(**self.model_dump())
