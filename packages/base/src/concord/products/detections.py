from datetime import datetime
from pathlib import Path

import pandas as pd
from concord.enums import Platform, Region, Sensor
from concord.products.base import DataProduct
from concord.types import GeoJSON
from concord.utils import tstr
from pydantic import BaseModel
from shapely import Polygon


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
