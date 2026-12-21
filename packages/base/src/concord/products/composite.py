import logging
import tempfile
from datetime import datetime
from pathlib import Path

from concord.enums import Platform, Sensor
from concord.time import format_time
from rasterio.shutil import copy
from satpy.scene import Scene

from .base import FileBackedDataProduct

logger = logging.getLogger(__name__)


class Composite(FileBackedDataProduct):
    platform: Platform
    sensor: Sensor
    scene_time: datetime
    composite_name: str

    @property
    def path(self) -> Path:
        """Return the path to the composite file."""
        return (
            Path('composites') /
            self.sensor.path_value /
            self.composite_name /
            self.platform.path_value /
            self.scene_time.strftime('%Y-%m-%d') /
            format_time(self.scene_time, 'tif')
        )

    def write_geotiff(
        self,
        scene: Scene,
        tmp_dir: Path
    ) -> Path:
        """Create and save a composite GeoTIFF file from the given Satpy
        scene."""

        with tempfile.TemporaryDirectory(dir=tmp_dir) as tmp_composite_dir:
            # Create temporary composite file.
            tmp_composite_path = Path(tmp_composite_dir) / f'{self.composite_name}.tif'
            scene.load([self.composite_name])
            logger.info('Saving temporary %s composite', self.composite_name)
            scene.save_dataset(
                self.composite_name,
                str(tmp_composite_path.resolve()),
                writer='geotiff',
                compress='deflate'
            )

            # Save the composite as a COG file to its final destination.
            out_path = tmp_dir / f'{self.composite_name}.tif'
            logger.info('Saving %s COG composite to %s', self.composite_name, out_path)
            copy(
                str(tmp_composite_path.resolve()),
                str(out_path.resolve()),
                driver="COG",
                COMPRESS="ZSTD",
                BLOCKSIZE=512,
            )

        return out_path
