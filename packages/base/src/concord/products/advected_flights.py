from datetime import datetime
from pathlib import Path

from concord.enums import Region
from concord.utils import tstr

from .base import FileBackedDataProduct

# TODO: Do we need some sort of scene list/time list for this at a daily
# resolution? We definitely want to be able to determine which days have
# advected flight data.

class AdvectedTrajectories(FileBackedDataProduct):
    time: datetime
    region: Region

    @property
    def path(self) -> Path:
        return (
            Path('advected-trajectories') /
            self.region.path_value /
            self.time.strftime('%Y-%m-%d') /
            tstr(self.time, suffix='nc')
        )

    def alt_path(self, file_type: str) -> Path | None:
        if file_type != 'tiles':
            return None
        return (
            Path('advected-trajectory-tiles') /
            self.region.path_value /
            self.time.strftime('%Y-%m-%d') /
            tstr(self.time, suffix='pmtiles')
        )
