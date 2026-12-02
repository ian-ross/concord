from datetime import datetime
from pathlib import Path

from concord.extent import Extent
from concord.products.base import DataProduct
from concord.utils import tstr

# TODO: Do we need some sort of scene list/time list for this at a daily
# resolution? We definitely want to be able to determine which days have
# advected flight data.

class AdvectedTrajectories(DataProduct):
    time: datetime
    extent: Extent

    @property
    def path(self) -> Path:
        return (
            Path('advected-trajectories') /
            str(self.extent) /
            self.time.strftime('%Y-%m-%d') /
            tstr(self.time, suffix='nc')
        )

    @property
    def tile_path(self) -> Path:
        return (
            Path('advected-trajectory-tiles') /
            str(self.extent) /
            self.time.strftime('%Y-%m-%d') /
            tstr(self.time, suffix='pmtiles')
        )
