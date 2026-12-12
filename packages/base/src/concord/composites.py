from collections.abc import Iterator, Mapping
from typing import cast

from concord.enums import Sensor
from satpy.composites.config_loader import load_compositor_configs_for_sensor
from satpy.composites.core import CompositeBase
from satpy.dataset.dataid import DataID, DataQuery

SENSOR_NAMES = {
    Sensor.ABI: 'abi',
    Sensor.VIIRS: 'viirs',
}


def composite_dependencies(
        sensor: Sensor, name: str, include_optional: bool = False
) -> set[str]:
    loaded_composites, _, _ = load_compositor_configs_for_sensor(
        SENSOR_NAMES[sensor]
    )
    composites = cast(dict[DataID, CompositeBase], loaded_composites)

    by_name = {
        key['name']: comp
        for key, comp in composites.items()
    }

    def expand(dep: object) -> Iterator[object]:
        if isinstance(dep, (Mapping, DataQuery)):
            dep = dep.get('name', dep.get('wavelength', dep))

        if not isinstance(dep, str) or dep not in by_name:
            yield dep
            return

        comp = by_name[dep]

        for prereq in comp.attrs['prerequisites']:
            yield from expand(prereq)

        if include_optional:
            for prereq in comp.attrs['optional_prerequisites']:
                yield from expand(prereq)

    if name not in by_name:
        raise KeyError(name)

    result = set(expand(name))
    if not all(isinstance(dep, str) for dep in result):
        raise ValueError(f'Non-string dependency found for {name}: {result}')
    return {dep for dep in result if isinstance(dep, str)}
