from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import rasterio
from concord.enums import Platform, Region, Sensor
from concord.grid import LCC_GRID
from concord.products.detections import DetectionComponent, DetectionMask
from pyresample.geometry import AreaDefinition
from rasterio.transform import from_bounds

SCENE_TIME = datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC)


def test_write_geotiff_writes_binary_mask_as_cog(tmp_path: Path):
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:4326',
        4,
        3,
        (-10.0, 20.0, 10.0, 35.0),
    )
    source_mask = np.array(
        [
            [False, True, False, False],
            [False, True, False, False],
            [False, False, False, True],
        ]
    )
    detection_mask = DetectionMask.from_mask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=source_mask,
        area=area,
    )

    path = detection_mask.write_geotiff(tmp_path)

    with rasterio.open(path) as dataset:
        assert dataset.shape == area.shape
        assert dataset.count == 1
        assert dataset.dtypes == ('uint8',)
        assert dataset.nodata == 0
        assert dataset.crs == area.crs
        assert dataset.transform == from_bounds(
            *area.area_extent,
            width=area.width,
            height=area.height,
        )
        assert dataset.tags(ns='IMAGE_STRUCTURE')['LAYOUT'] == 'COG'
        np.testing.assert_array_equal(dataset.read(1), source_mask.astype(np.uint8))


def test_goes_abi_conus_uses_lcc_grid_without_area_info():
    detection_mask = DetectionMask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=[],
    )

    assert detection_mask._area_definition() is LCC_GRID.area


def test_area_definition_is_required_for_other_regions():
    detection_mask = DetectionMask(
        platform=Platform.NOAA_20,
        sensor=Sensor.VIIRS,
        region=Region.CONCORD_CONUS,
        scene_time=SCENE_TIME,
        mask=[],
    )

    with pytest.raises(ValueError, match='no area definition available'):
        detection_mask._area_definition()


def test_write_geotiff_rejects_pixels_outside_area(tmp_path: Path):
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:4326',
        2,
        2,
        (-10.0, 20.0, 10.0, 35.0),
    )
    detection_mask = DetectionMask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        area_info={
            'area_id': area.area_id,
            'description': area.description,
            'proj_id': area.proj_id,
            'projection': area.crs.to_wkt(),
            'width': area.width,
            'height': area.height,
            'area_extent': area.area_extent,
        },
        scene_time=SCENE_TIME,
        mask=[DetectionComponent(component_id=1, pixels=[(2, 0)])],
    )

    with pytest.raises(ValueError, match='outside the 2x2 mask area'):
        detection_mask.write_geotiff(tmp_path)
