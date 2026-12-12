from typing import cast

import dask.array as da
import numpy as np
import pytest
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


def test_blend_scenes_rejects_a_single_dataset_string():
    with pytest.raises(TypeError, match='iterable, not a string'):
        blend_scenes(Scene(), Scene(), {'C11'})


def test_blend_scenes_rejects_unaligned_grids():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2.1, 2, 6.1, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    with pytest.raises(ValueError, match='do not align'):
        blend_scenes(full_disk, conus, {'C11'})


def test_blend_scenes_rejects_blend_width_larger_than_conus():
    full_disk_area = make_area('full_disk', 8, 6, (0, 0, 8, 6))
    conus_area = make_area('conus', 4, 3, (2, 2, 6, 5))
    full_disk = make_scene(
        'C11', np.zeros((6, 8), dtype=np.float32), full_disk_area
    )
    conus = make_scene(
        'C11', np.full((3, 4), 10, dtype=np.float32), conus_area
    )

    with pytest.raises(ValueError, match='half of the CONUS dataset'):
        blend_scenes(full_disk, conus, {'C11'}, blend_width=2)
