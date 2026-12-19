from __future__ import annotations

from functools import reduce
import operator
from importlib.resources import files

from concord.composites import composite_dependencies
from concord.enums import Sensor
from concord.instruments import Detector
from concord.versions import VersionedComponent, Versions

DETECTION_MODEL_DIR = files('concord.assets') / 'models' / 'goes-abi-detection'


def load_detector(sensor: Sensor, versions: Versions):
    match sensor:
        case Sensor.ABI:
            model_name = versions[VersionedComponent.GOES_ABI_DETECTION_MODEL]
        case Sensor.VIIRS:
            model_name = versions[VersionedComponent.VIIRS_DETECTION_MODEL]
        case _:
            raise ValueError(f'Unsupported sensor: {sensor}')

    return Detector.load(DETECTION_MODEL_DIR / model_name)


def required_channels(sensor: Sensor, versions: Versions) -> set[str]:
    detector = load_detector(sensor, versions)

    # Identify required channels: all composites plus the detector.
    return (
        reduce(
            operator.or_,
            (composite_dependencies(sensor, name)
             for name in versions[VersionedComponent.BASE_COMPOSITE_NAMES].split(','))
        ) | detector.channels
    )
