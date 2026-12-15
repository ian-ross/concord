from typing import cast

import dask.array as da
import numpy as np
import xarray as xr
from concord.instruments.goes_abi.blend import blend_scenes
from pyresample.geometry import AreaDefinition
from satpy.scene import Scene

PROJECTION = {'proj': 'eqc', 'datum': 'WGS84'}


def make_area(
        name: str,
        width: int,
        height: int,
        extent: tuple[float, float, float, float]
) -> AreaDefinition:
    return AreaDefinition(
        name,
        name,
        name,
        PROJECTION,
        width,
        height,
        extent
    )


def make_scene(
        name: str,
        values: np.ndarray,
        area: AreaDefinition
) -> Scene:
    scene = Scene()
    scene[name] = xr.DataArray(
        da.from_array(values, chunks='auto'),
        dims=('y', 'x'),
        name=name,
        attrs={
            'area': area,
            'calibration': 'brightness_temperature',
        },
    )
    return scene


def test_blend_scenes_lazily_blends_conus_into_full_disk():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2, 2, 6, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    result = blend_scenes(full_disk, conus, {'C11'}, blend_width=1)

    blended = cast(xr.DataArray, result['C11'])
    assert isinstance(blended.data, da.Array)
    assert blended.attrs['area'] is full_disk_area
    np.testing.assert_allclose(
        blended.compute().values,
        np.array([
            [0, 0, 0, 0, 0, 0, 0, 0],
            [0, 0, 5, 5, 5, 5, 0, 0],
            [0, 0, 5, 10, 10, 5, 0, 0],
            [0, 0, 5, 5, 5, 5, 0, 0],
            [0, 0, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 0, 0, 0],
        ], dtype=np.float32),
    )


def test_blend_scenes_does_not_modify_source_data():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2, 2, 6, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    blend_scenes(full_disk, conus, {'C11'}, blend_width=0)

    full_disk_data = cast(xr.DataArray, full_disk['C11'])
    conus_data = cast(xr.DataArray, conus['C11'])
    np.testing.assert_array_equal(
        full_disk_data.compute().values,
        np.zeros((6, 8), dtype=np.float32),
    )
    np.testing.assert_array_equal(
        conus_data.compute().values,
        np.full((3, 4), 10, dtype=np.float32),
    )


def test_blend_scenes_copies_full_disk_scene_attributes():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2, 2, 6, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    full_disk.attrs['source'] = 'full-disk'
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    result = blend_scenes(full_disk, conus, {'C11'}, blend_width=0)

    assert result.attrs == {'source': 'full-disk'}
    assert result.attrs is not full_disk.attrs


def test_blend_scenes_places_unaligned_grid_at_nearest_full_disk_cells():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2.1, 2, 6.1, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    result = blend_scenes(full_disk, conus, {'C11'}, blend_width=0)

    blended = cast(xr.DataArray, result['C11'])
    expected = np.zeros((6, 8), dtype=np.float32)
    expected[1:4, 2:6] = 10
    np.testing.assert_array_equal(blended.compute().values, expected)


def test_blend_scenes_supports_blend_width_larger_than_half_the_conus_height():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2, 2, 6, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    result = blend_scenes(full_disk, conus, {'C11'}, blend_width=2)

    blended = cast(xr.DataArray, result['C11']).compute().values
    low = 5 * (1 + np.tanh(-0.25))
    high = 5 * (1 + np.tanh(0.25))
    np.testing.assert_allclose(
        blended[1:4, 2:6],
        np.array([
            [low, low, low, low],
            [low, high, high, low],
            [low, low, low, low],
        ]),
    )
