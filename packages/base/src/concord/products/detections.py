from __future__ import annotations

import logging
import tempfile
from datetime import datetime
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd
from concord.enums import Platform, Region, Sensor
from concord.grid import LCC_GRID
from concord.products.base import DataProduct
from concord.types import GeoJSON
from concord.utils import tstr
from pydantic import BaseModel
from pyresample.geometry import AreaDefinition
from rasterio import open as rasterio_open
from rasterio.shutil import copy
from rasterio.transform import from_bounds
from shapely import Polygon
from skimage.measure import label

from .area_info import AreaInfo

logger = logging.getLogger(__name__)


class DetectionComponent(BaseModel):
    # QUESTION: Do we really need the IDs here? ANSWER: I think so, yes,
    # because we're going to be using them in attributions, timelines, etc. The
    # containing DetectionMask product will need a method to return a canonical
    # unique ID for each DetectionComponent, based on the platform, sensor,
    # region, scene_time, and component_id.
    component_id: int
    pixels: list[tuple[int, int]]


# TODO: This isn't quite right. For a LEO satellite pass, we need more
# information to assign pixels to physical locations. I think this means that
# we need a more general LCC grid class. For LEO passes, we will make a
# swath-centered grid with a resolution selected based on the sensor.

# TODO: This might also be slightly backwards. If we're storing the detections
# in Parquet files, this should be a file-backed product, but this makes it
# look more like a database-backed product.

class DetectionMask(DataProduct):
    platform: Platform
    sensor: Sensor
    region: Region
    area_info: AreaInfo | None = None
    scene_time: datetime
    mask: list[DetectionComponent]

    def to_dataframe(self) -> pd.DataFrame:
        """Convert the detection mask to a pandas DataFrame."""
        rows = []
        for component in self.mask:
            for pixel in component.pixels:
                rows.append({
                    'component_id': component.component_id,
                    'pixel_x': pixel[0],
                    'pixel_y': pixel[1]
                })
        return pd.DataFrame(rows)

    @property
    def path(self) -> Path:
        return (
            Path('detection-masks') /
            self.platform.path_value /
            self.sensor.path_value /
            self.region.path_value /
            self.scene_time.strftime('%Y-%m-%d') /
            tstr(self.scene_time, 'parquet')
        )

    @classmethod
    def from_mask(
        cls,
        platform: Platform,
        sensor: Sensor,
        region: Region,
        scene_time: datetime,
        mask: np.ndarray,
        area: AreaDefinition | None = None
    ) -> DetectionMask:
        labels, num_labels = label(mask, return_num=True) # type: ignore
        components = [
            DetectionComponent(
                component_id=component_id,
                pixels=list(zip(*np.where(labels == component_id)))
            )
            for component_id in range(1, cast(int, num_labels) + 1)
        ]
        area_info = AreaInfo.from_area(area) if area is not None else None
        return cls(
            platform=platform,
            sensor=sensor,
            region=region,
            area_info=area_info,
            scene_time=scene_time,
            mask=components
        )

    def _area_definition(self) -> AreaDefinition:
        if self.area_info is not None:
            return self.area_info.to_area()

        match self.region:
            case Region.GOES_ABI_CONUS:
                return LCC_GRID.area
            case _:
                raise ValueError(
                    f'no area definition available for region {self.region.value}'
                )

    def _binary_mask(self, area: AreaDefinition) -> np.ndarray:
        mask = np.zeros(area.shape, dtype=np.uint8)
        for component in self.mask:
            for row, column in component.pixels:
                if not (0 <= row < area.height and 0 <= column < area.width):
                    raise ValueError(
                        f'detection pixel ({row}, {column}) is outside '
                        f'the {area.height}x{area.width} mask area'
                    )
                mask[row, column] = 1
        return mask

    def write_geotiff(self, tmp_dir: Path) -> Path:
        area = self._area_definition()
        mask = self._binary_mask(area)
        transform = from_bounds(
            *area.area_extent,
            width=area.width,
            height=area.height
        )

        with tempfile.TemporaryDirectory(dir=tmp_dir) as tmp_geotiff_dir:
            tmp_geotiff_path = Path(tmp_geotiff_dir) / 'detection_mask.tif'
            with rasterio_open(
                tmp_geotiff_path,
                'w',
                driver='GTiff',
                width=area.width,
                height=area.height,
                count=1,
                dtype=mask.dtype,
                crs=area.crs,
                transform=transform,
                nodata=0,
            ) as dataset:
                dataset.write(mask, 1)

            out_path = tmp_dir / tstr(self.scene_time, 'tif')
            logger.info('Saving COG detection mask to %s', out_path)
            copy(
                str(tmp_geotiff_path.resolve()),
                str(out_path.resolve()),
                driver='COG',
                COMPRESS='ZSTD',
                BLOCKSIZE=512,
                OVERVIEW_RESAMPLING='NEAREST',
            )
        return out_path

    def outlines(self) -> DetectionOutlines:
        # TODO: FIX THIS
        outlines = [
            DetectionOutline(
                component_id=component.component_id,
                geometry=Polygon([tuple(pixel) for pixel in component.pixels])
            )
            for component in self.mask
        ]
        return DetectionOutlines(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            scene_time=self.scene_time,
            outlines=outlines
        )


class DetectionOutline(BaseModel):
    # QUESTION: Do we really need the IDs here?
    component_id: int
    geometry: GeoJSON[Polygon]


class DetectionOutlines(DataProduct):
    platform: Platform
    sensor: Sensor
    region: Region
    scene_time: datetime
    outlines: list[DetectionOutline]
