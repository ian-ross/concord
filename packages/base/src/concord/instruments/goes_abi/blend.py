from __future__ import annotations

from typing import cast

import dask.array as da
import numpy as np
import xarray as xr
from pyresample.geometry import AreaDefinition
from satpy.dataset.dataid import DataID
from satpy.scene import Scene


def blend_scenes(
        full_disk_scene: Scene,
        conus_scene: Scene,
        datasets: set[str],
        blend_width: int = 15
) -> Scene:
    """Load and blend GOES ABI datasets from full-disk and CONUS scenes.

    The returned scene uses the full-disk area. Each requested dataset is
    replaced by CONUS data inside the CONUS area, with a sigmoid transition at
    its edge. Satpy and Dask keep source reads and blend calculations lazy.

    The source scenes are changed only by ``Scene.load``. Their datasets are
    not modified.
    """
    full_disk_scene.load(datasets)
    conus_scene.load(datasets)

    result = Scene()
    result.attrs = full_disk_scene.attrs.copy()
    for query in datasets:
        full_disk = cast(xr.DataArray, full_disk_scene[query])
        conus = cast(xr.DataArray, conus_scene[query])
        blended = _blend_dataset(full_disk, conus, blend_width)
        result[DataID.from_dataarray(full_disk)] = blended

    return result


def _blend_dataset(
        full_disk: xr.DataArray,
        conus: xr.DataArray,
        blend_width: int
) -> xr.DataArray:
    full_disk_area = cast(AreaDefinition, full_disk.attrs.get('area'))
    conus_area = cast(AreaDefinition, conus.attrs.get('area'))

    y_slice, x_slice = _find_inner_slices(full_disk_area, conus_area)
    conus_shape = (conus.shape[0], conus.shape[1])

    dtype = np.result_type(full_disk.dtype, conus.dtype, np.float32)
    output_data = full_disk.data.astype(dtype).copy()
    output = full_disk.copy(data=output_data)
    selection = {
        full_disk.dims[0]: y_slice,
        full_disk.dims[1]: x_slice,
    }
    full_disk_inner = output.isel(selection)
    conus_data = conus.data.astype(dtype)

    if blend_width == 0:
        blended_data = conus_data
    else:
        weight = _blend_weight(conus_shape, blend_width)
        blended_data = (
            full_disk_inner.data
            + weight * (conus_data - full_disk_inner.data)
        )

    output[selection] = full_disk_inner.copy(data=blended_data)
    output.attrs = full_disk.attrs.copy()
    output.name = full_disk.name
    return output


def _find_inner_slices(
        full_disk_area: AreaDefinition,
        conus_area: AreaDefinition
) -> tuple[slice, slice]:
    full_disk_x, full_disk_y = full_disk_area.get_proj_vectors()
    conus_x, conus_y = conus_area.get_proj_vectors()

    x_slice = _find_axis_slice(full_disk_x, conus_x)
    y_slice = _find_axis_slice(full_disk_y, conus_y)
    return y_slice, x_slice


def _find_axis_slice(
        outer_coordinates: np.ndarray,
        inner_coordinates: np.ndarray
) -> slice:
    start = int(np.argmin(np.abs(outer_coordinates - inner_coordinates[0])))
    stop = start + len(inner_coordinates)
    return slice(start, stop)


def _blend_weight(
        shape: tuple[int, int],
        blend_width: int
) -> da.Array:
    y_weight = da.from_array(
        _axis_weight(shape[0], blend_width),
        chunks='auto'
    )
    x_weight = da.from_array(
        _axis_weight(shape[1], blend_width),
        chunks='auto'
    )
    return da.minimum(y_weight[:, None], x_weight[None, :])


def _axis_weight(length: int, blend_width: int) -> np.ndarray:
    distance = np.minimum(np.arange(length), np.arange(length)[::-1])
    weight = np.ones(length, dtype=np.float32)
    edge = distance < blend_width
    sigmoid_coordinate = distance[edge] - blend_width / 2 + 0.5
    weight[edge] = 0.5 * (1.0 + np.tanh(sigmoid_coordinate / 2.0))
    return weight
