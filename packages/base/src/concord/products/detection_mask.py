from __future__ import annotations

import logging
import tempfile
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np
import pandas as pd
from concord.enums import Platform, Region, Sensor
from concord.grid import LCC_GRID
from concord.time import format_time
from pydantic import BaseModel, Field
from pyresample.geometry import AreaDefinition
from rasterio import open as rasterio_open
from rasterio.shutil import copy
from rasterio.transform import from_bounds
from shapely import Polygon
from shapely.ops import unary_union
from skimage.measure import label

from .area_info import AreaInfo
from .base import FileBackedDataProduct
from .detection_outlines import DetectionOutline, DetectionOutlines

if TYPE_CHECKING:
    from concord.storage.interface import Store

logger = logging.getLogger(__name__)


class DetectionComponent(BaseModel):
    """A single connected component of a detection mask. Each component has a
    unique ID and a list of pixel coordinates that belong to the component.

    We include IDs here because we're going to be using detection components in
    attributions, timelines, etc."""

    component_id: int
    pixels: list[tuple[int, int]]

    def unique_id(self, detection_mask: DetectionMask) -> str:
        """Return a canonical unique ID for this DetectionComponent, based on
        the containing DetectionMask product."""
        return (
            f'{detection_mask.sensor.path_value}/'
            f'{detection_mask.platform.path_value}/'
            f'{detection_mask.region.path_value}/'
            f'{format_time(detection_mask.scene_time)}/'
            f'{self.component_id}'
        )


# TODO: This might also be slightly backwards. If we're storing the detections
# in Parquet files, this should be a file-backed product, but this makes it
# look more like a database-backed product.

class DetectionMask(FileBackedDataProduct):
    platform: Platform
    sensor: Sensor
    region: Region
    area_info: AreaInfo | None = None
    scene_time: datetime
    mask: list[DetectionComponent] = Field(default_factory=list)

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

    def fill_from_store(self, store: Store) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_file = Path(tmp_dir) / 'mask.parquet'
            store.retrieve_file(self.path, tmp_file)
            df = pd.read_parquet(tmp_file)
            self.mask = [
                DetectionComponent(
                    component_id=cast(int, component_id),
                    pixels=list(zip(group['pixel_x'], group['pixel_y']))
                )
                for component_id, group in df.groupby('component_id')
            ]

    @property
    def path(self) -> Path:
        return (
            Path('detection-masks') /
            self.sensor.path_value /
            self.platform.path_value /
            self.region.path_value /
            self.scene_time.strftime('%Y-%m-%d') /
            format_time(self.scene_time, 'parquet')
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
        labels, num_labels = label(
            mask,
            connectivity=1,
            return_num=True
        ) # type: ignore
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

    @staticmethod
    def _validate_pixel(
        area: AreaDefinition,
        row: int,
        column: int
    ) -> None:
        if not (0 <= row < area.height and 0 <= column < area.width):
            raise ValueError(
                f'detection pixel ({row}, {column}) is outside '
                f'the {area.height}x{area.width} mask area'
            )

    def _binary_mask(self, area: AreaDefinition) -> np.ndarray:
        mask = np.zeros(area.shape, dtype=np.uint8)
        for component in self.mask:
            for row, column in component.pixels:
                self._validate_pixel(area, row, column)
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

            out_path = tmp_dir / format_time(self.scene_time, 'tif')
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
        area = self._area_definition()
        xmin, ymin, xmax, ymax = area.area_extent
        pixel_width = (xmax - xmin) / area.width
        pixel_height = (ymax - ymin) / area.height

        outlines = []
        for component in self.mask:
            if not component.pixels:
                raise ValueError(
                    f'detection component {component.component_id} has no pixels'
                )

            rows = np.array([pixel[0] for pixel in component.pixels])
            columns = np.array([pixel[1] for pixel in component.pixels])
            for row, column in component.pixels:
                self._validate_pixel(area, row, column)

            left = xmin + columns * pixel_width
            right = left + pixel_width
            top = ymax - rows * pixel_height
            bottom = top - pixel_height
            xs = np.column_stack((left, right, right, left))
            ys = np.column_stack((top, top, bottom, bottom))
            longitudes, latitudes = (
                area.get_lonlat_from_projection_coordinates(xs, ys)
            )
            cells = [
                Polygon([
                    (float(longitude), float(latitude))
                    for longitude, latitude in zip(
                        cell_longitudes,
                        cell_latitudes,
                        strict=True
                    )
                ])
                for cell_longitudes, cell_latitudes in zip(
                    longitudes,
                    latitudes,
                    strict=True
                )
            ]
            geometry = unary_union(cells)
            if geometry.geom_type != 'Polygon':
                raise ValueError(
                    f'detection component {component.component_id} does not '
                    'form a single polygon'
                )
            geometry = cast(Polygon, geometry)
            outlines.append(DetectionOutline(
                component_id=component.component_id,
                geometry=geometry
            ))

        return DetectionOutlines(
            platform=self.platform,
            sensor=self.sensor,
            region=self.region,
            scene_time=self.scene_time,
            outlines=outlines
        )
