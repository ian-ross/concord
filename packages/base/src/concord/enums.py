from enum import Enum

from concord.extent import Extent


class PathValueEnum(str, Enum):
    @property
    def path_value(self) -> str:
        return self.value.replace(' ', '-').lower()


class Platform(PathValueEnum):
    GOES_19 = 'GOES-19'
    GOES_18 = 'GOES-18'
    NOAA_20 = 'NOAA-20'
    NOAA_21 = 'NOAA-21'
    SUOMI_NPP = 'Suomi-NPP'
    GMN_CAMERA = 'GMN'
    OTHER_CAMERA = 'camera'


class Sensor(PathValueEnum):
    ABI = 'GOES ABI'
    VIIRS = 'VIIRS'
    CAMERA = 'camera'


class Region(PathValueEnum):
    CONCORD_CONUS = 'CONUS'
    GOES_ABI_CONUS = 'GOES ABI CONUS'
    GOES_ABI_FULL_DISK = 'GOES ABI full disk'

    @property
    def extent(self) -> Extent:
        match self:
            case Region.CONCORD_CONUS:
                return Extent(north=60.00, south=0.00, east=-50.00, west=-140.00)
            case Region.GOES_ABI_CONUS:
                return Extent(north=56.76, south=14.57, east=-52.95, west=-152.11)
            case Region.GOES_ABI_FULL_DISK:
                return Extent(north=81.33, south=-81.33, east=6.30, west=-156.30)
