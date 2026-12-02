import numpy as np
from concord.enums import Platform, Region, Sensor
from concord.products.base import DataProduct


class Mask(DataProduct):
    platform: Platform
    sensor: Sensor
    region: Region
    mask: np.ndarray


class Outlines(DataProduct):
    platform: Platform
    sensor: Sensor
    region: Region
     # TODO: What's the right type here?
    outlines: np.ndarray
