from enum import Enum

from concord.extent import Extent


class Platform(str, Enum):
    GOES_19 = 'GOES-19'
    GOES_18 = 'GOES-18'
    NOAA_20 = 'NOAA-20'
    NOAA_21 = 'NOAA-21'
    SUOMI_NPP = 'Suomi-NPP'
    GMN_CAMERA = 'GMN camera'
    OTHER_CAMERA = 'Other camera'


class Sensor(str, Enum):
    ABI = 'GOES ABI'
    VIIRS = 'VIIRS'
    CAMERA = 'camera'


class Region(str, Enum):
    CONUS = 'CONUS'

    @property
    def extent(self) -> Extent:
        match self:
            case Region.CONUS:
                return Extent(north=60.0, south=0.0, east=-50.0, west=-140.0)

    @property
    def path_value(self) -> str:
        return self.value.lower()
