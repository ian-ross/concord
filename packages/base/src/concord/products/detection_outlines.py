from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

from concord.enums import Platform, Region, Sensor
from concord.time import format_time
from concord.types import GeoJSON
from pydantic import BaseModel
from shapely import Polygon

from .base import DataProduct

logger = logging.getLogger(__name__)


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

    def write_geojson(self, tmp_dir: Path) -> Path:
        feature_collection = {
            'type': 'FeatureCollection',
            'features': [
                {
                    'type': 'Feature',
                    'properties': {
                        'component_id': outline.component_id
                    },
                    'geometry': outline.model_dump(mode='json')['geometry']
                }
                for outline in self.outlines
            ]
        }
        out_path = tmp_dir / format_time(self.scene_time, 'geojson')
        logger.info('Saving detection outlines to %s', out_path)
        out_path.write_text(
            json.dumps(feature_collection, indent=2),
            encoding='utf-8'
        )
        return out_path
