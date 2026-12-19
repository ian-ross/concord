from importlib.resources import files
from typing import cast
from unittest.mock import Mock

import numpy as np
import pytest
import xarray as xr
from concord import composites as composites_module
from concord.composites import composite_dependencies
from concord.enums import Sensor
from satpy._config import get_entry_points_config_dirs
from satpy.composites.config_loader import load_compositor_configs_for_sensor
from satpy.composites.core import CompositeBase
from satpy.dataset.dataid import DataID, DataQuery
from satpy.enhancements.enhancer import get_enhanced_image


def _sensor_composites(sensor: str) -> dict[str, CompositeBase]:
    loaded, _, _ = load_compositor_configs_for_sensor(sensor)
    composites = cast(dict[DataID, CompositeBase], loaded)
    return {
        str(data_id.get('name')): compositor
        for data_id, compositor in composites.items()
    }


def test_satpy_discovers_concord_config():
    config_dir = str(files('concord.satpy_config') / 'etc')

    assert config_dir in get_entry_points_config_dirs('satpy.composites')
    assert config_dir in get_entry_points_config_dirs('satpy.enhancements')
    assert 'ash' in _sensor_composites('abi')
    assert 'human' in _sensor_composites('abi')
    assert 'ash' in _sensor_composites('viirs')
    assert 'human' in _sensor_composites('viirs')


def test_human_composite_dependencies():
    assert composite_dependencies(Sensor.ABI, 'human') == {
        'C07', 'C13', 'C14', 'C16'
    }
    assert composite_dependencies(Sensor.VIIRS, 'human') == {
        'M13', 'M15', 'M16'
    }


class CompositeKey:
    def __init__(self, name: str):
        self.name = name

    def __getitem__(self, key: str):
        if key != 'name':
            raise KeyError(key)
        return self.name


def test_composite_dependencies_rejects_non_string_and_missing_dependencies(
    monkeypatch,
):
    composites = {
        CompositeKey('root'): Mock(
            attrs={
                'prerequisites': [
                    DataQuery(name='nested'),
                    {'wavelength': 10.8},
                ]
            }
        ),
        CompositeKey('nested'): Mock(attrs={'prerequisites': ['C13']}),
    }
    monkeypatch.setattr(
        composites_module,
        'load_compositor_configs_for_sensor',
        lambda sensor: (composites, {}, {}),
    )

    with pytest.raises(ValueError, match='Non-string dependency'):
        composite_dependencies(Sensor.ABI, 'root')

    with pytest.raises(KeyError, match='missing'):
        composite_dependencies(Sensor.ABI, 'missing')


def test_abi_human_composite_channel_arithmetic():
    composites = _sensor_composites('abi')
    human = composites['human']
    channels = {
        'C07': xr.DataArray([[250.0, 270.0]], dims=('y', 'x')),
        'C13': xr.DataArray([[240.0, 260.0]], dims=('y', 'x')),
        'C14': xr.DataArray([[238.0, 257.0]], dims=('y', 'x')),
        'C16': xr.DataArray([[230.0, 225.0]], dims=('y', 'x')),
    }
    for channel in channels.values():
        channel.attrs['sensor'] = 'abi'

    differences = []
    prerequisites = cast(list[DataQuery], human.attrs['prerequisites'])
    for prerequisite in prerequisites:
        difference = composites[str(prerequisite.get('name'))]
        inputs = [
            channels[str(query.get('name'))]
            for query in cast(
                list[DataQuery], difference.attrs['prerequisites']
            )
        ]
        differences.append(difference(inputs))

    result = cast(xr.DataArray, human(differences))

    np.testing.assert_allclose(result.sel(bands='R'), [[2.0, 3.0]])
    np.testing.assert_allclose(result.sel(bands='G'), [[2.0, 3.0]])
    np.testing.assert_allclose(result.sel(bands='B'), [[20.0, 45.0]])
    assert result.attrs['standard_name'] == 'human_optimized_contrail'
    assert result.attrs['sensor'] == 'abi'


def test_viirs_human_composite_channel_arithmetic():
    composites = _sensor_composites('viirs')
    human = composites['human']
    channels = {
        'M13': xr.DataArray([[258.0, 302.0]], dims=('y', 'x')),
        'M15': xr.DataArray([[240.0, 260.0]], dims=('y', 'x')),
        'M16': xr.DataArray([[238.0, 257.0]], dims=('y', 'x')),
    }
    for channel in channels.values():
        channel.attrs['sensor'] = 'viirs'

    differences = []
    prerequisites = cast(list[DataQuery], human.attrs['prerequisites'])
    for prerequisite in prerequisites:
        difference = composites[str(prerequisite.get('name'))]
        inputs = [
            channels[str(query.get('name'))]
            for query in cast(
                list[DataQuery], difference.attrs['prerequisites']
            )
        ]
        differences.append(difference(inputs))

    result = cast(xr.DataArray, human(differences))

    np.testing.assert_allclose(result.sel(bands='R'), [[2.0, 3.0]])
    np.testing.assert_allclose(result.sel(bands='G'), [[2.0, 3.0]])
    np.testing.assert_allclose(result.sel(bands='B'), [[20.0, 45.0]])
    assert result.attrs['standard_name'] == 'human_optimized_contrail'
    assert result.attrs['sensor'] == 'viirs'


@pytest.mark.parametrize('sensor', ['abi', 'viirs'])
def test_human_enhancement_matches_selected_11_definition(sensor: str):
    minimum = np.array([
        0.9693530579144082,
        -0.013570965469571261,
        12.488605643240662,
    ])
    maximum = np.array([
        2.4791983517591394,
        3.408269973718179,
        46.8882661741454,
    ])
    gamma = np.array([
        2.4387759018792536,
        1.0769613492611676,
        0.9411365807650028,
    ])
    fractions = np.array([-0.25, 0.0, 0.5, 1.0, 1.25])
    values = minimum[:, None] + fractions[None, :] * (
        maximum - minimum
    )[:, None]
    data = xr.DataArray(
        values[:, None, :],
        dims=('bands', 'y', 'x'),
        coords={'bands': ['R', 'G', 'B']},
        attrs={
            'name': 'human',
            'standard_name': 'human_optimized_contrail',
            'sensor': sensor,
        },
    )

    enhanced = cast(xr.DataArray, get_enhanced_image(data).data.compute())
    result = np.asarray(enhanced.data)
    expected = np.clip(fractions, 0.0, 1.0)[None, :] ** (
        1.0 / gamma[:, None]
    )

    np.testing.assert_allclose(result[:, 0, :], expected)
