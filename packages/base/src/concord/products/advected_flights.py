from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from concord.extent import Extent
from concord.utils import tstr


class AdvectedTrajectories(BaseModel):
    time: datetime
    extent: Extent

    @property
    def path(self) -> Path:
        return (
            Path('advected_trajectories') /
            str(self.extent) /
            self.time.strftime('%Y-%m-%d') /
            tstr(self.time, suffix='nc')
        )
