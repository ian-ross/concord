from typing import Self

import numpy as np
from pydantic import BaseModel, model_validator


class Extent(BaseModel):
    """A latitude/longitude extent.

    The extent is defined by a lower-left corner (southwest) and an upper-right
    corner (northeast). The extent is inclusive of its edges.

    An extent may cross the date line by giving a lower-left longitude greater
    than its upper-right longitude.

    An extent may also cover the entire globe by giving a lower-left longitude
    equal to its upper-right longitude. In this case, the extent is considered
    to contain all longitudes, and the east/west edges are ignored.
    """
    north: float
    south: float
    east: float
    west: float

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        if not -90.0 <= self.south <= 90.0:
            raise ValueError("south latitude must be between -90 and 90")
        if not -90.0 <= self.north <= 90.0:
            raise ValueError("north latitude must be between -90 and 90")
        if self.south >= self.north:
            raise ValueError("south latitude must be below north latitude")
        if not -180.0 <= self.west <= 180.0:
            raise ValueError("west longitude must be between -180 and 180")
        if not -180.0 <= self.east <= 180.0:
            raise ValueError("east longitude must be between -180 and 180")

        if self.east == self.west:
            raise ValueError("the extent must have nonzero longitude width")
        return self

    @property
    def all_longitudes(self) -> bool:
        return abs(self.east - self.west) == 360.0

    @property
    def longitude_width(self) -> float:
        if self.all_longitudes:
            return 360.0
        return (self.east - self.west) % 360.0

    def contains(
            self, lat: float | np.ndarray, lon: float | np.ndarray
    ) -> bool | np.ndarray:
        if isinstance(lat, np.ndarray) != isinstance(lon, np.ndarray):
            raise ValueError('lat and lon must both be scalars or both be numpy arrays')

        if isinstance(lat, np.ndarray) or isinstance(lon, np.ndarray):
            lat_mask = (lat >= self.south) & (lat <= self.north)
            if self.all_longitudes:
                return lat_mask
            offset = (lon - self.west) % 360.0
            lon_mask = offset <= self.longitude_width
            return lat_mask & lon_mask

        if not self.south <= lat <= self.north:
            return False
        if self.all_longitudes:
            return True
        offset = (lon - self.west) % 360.0
        return offset <= self.longitude_width

    def __str__(self) -> str:
        s = f'{self.south:.2f}:{self.north:.2f},'
        if self.all_longitudes:
            s += 'ALL'
        else:
            s += f'{self.west:.2f}:{self.east:.2f}'
        return s


# TODO: Handle other extents. (Named regions?)
BASE_EXTENT = Extent(north=60.0, south=0.0, east=-50.0, west=-140.0)
