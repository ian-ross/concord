from datetime import datetime
from pathlib import Path

from concord.enums import Platform, Sensor
from concord.products.base import DataProduct
from concord.utils import tstr


class Composite(DataProduct):
    platform: Platform
    sensor: Sensor
    scene_time: datetime
    composite_name: str

    @property
    def path(self) -> Path:
        """Return the path to the composite file."""
        return (
            Path('composites') /
            self.platform.path_value /
            self.sensor.path_value /
            self.composite_name /
            self.scene_time.strftime('%Y-%m-%d') /
            tstr(self.scene_time, 'tif')
        )
