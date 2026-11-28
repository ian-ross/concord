from enum import Enum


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
