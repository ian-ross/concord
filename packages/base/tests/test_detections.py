import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import rasterio
from concord.enums import Platform, Region, Sensor
from concord.grid import LCC_GRID
from concord.products import (
    AreaInfo,
    DetectionComponent,
    DetectionMask,
    DetectionOutline,
    DetectionOutlines,
)
from concord.products import detection_mask as detection_mask_module
from pyresample.geometry import AreaDefinition
from rasterio.transform import from_bounds
from shapely import Polygon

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


def test_from_mask_uses_one_connectivity():
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:4326',
        2,
        2,
        (0.0, 0.0, 2.0, 2.0),
    )
    source_mask = np.array([[True, False], [False, True]])

    detection_mask = DetectionMask.from_mask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=source_mask,
        area=area,
    )

    assert [component.component_id for component in detection_mask.mask] == [1, 2]
    assert [component.pixels for component in detection_mask.mask] == [
        [(0, 0)],
        [(1, 1)],
    ]


def test_outlines_merge_adjacent_cells_and_preserve_component_ids():
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:4326',
        3,
        2,
        (0.0, 0.0, 3.0, 2.0),
    )
    source_mask = np.array(
        [[True, True, False], [False, False, True]]
    )
    detection_mask = DetectionMask.from_mask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=source_mask,
        area=area,
    )

    result = detection_mask.outlines()

    assert [outline.component_id for outline in result.outlines] == [1, 2]
    assert result.outlines[0].geometry.area == 2.0
    assert result.outlines[0].geometry.bounds == (0.0, 1.0, 2.0, 2.0)
    assert result.outlines[1].geometry.area == pytest.approx(1.0)
    assert result.outlines[1].geometry.bounds == pytest.approx(
        (2.0, 0.0, 3.0, 1.0)
    )


def test_outlines_convert_projected_cell_corners_to_longitude_latitude():
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:3857',
        1,
        1,
        (-111319.49, 0.0, 0.0, 111325.14),
    )
    detection_mask = DetectionMask.from_mask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=np.ones((1, 1), dtype=bool),
        area=area,
    )

    geometry = detection_mask.outlines().outlines[0].geometry

    assert geometry.bounds == pytest.approx((-1.0, 0.0, 0.0, 1.0), abs=1e-5)


def test_empty_detection_mask_has_no_outlines():
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:4326',
        2,
        2,
        (0.0, 0.0, 2.0, 2.0),
    )
    detection_mask = DetectionMask.from_mask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=np.zeros((2, 2), dtype=bool),
        area=area,
    )

    assert detection_mask.outlines().outlines == []


def test_write_geojson_writes_outline_feature_collection(tmp_path: Path):
    outlines = DetectionOutlines(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        outlines=[
            DetectionOutline(
                component_id=7,
                geometry=Polygon([
                    (-100.0, 30.0),
                    (-99.0, 30.0),
                    (-99.0, 31.0),
                    (-100.0, 31.0),
                ])
            )
        ]
    )

    path = outlines.write_geojson(tmp_path)

    assert path == tmp_path / '20250102T030405Z.geojson'
    assert json.loads(path.read_text()) == {
        'type': 'FeatureCollection',
        'features': [
            {
                'type': 'Feature',
                'properties': {'component_id': 7},
                'geometry': {
                    'type': 'Polygon',
                    'coordinates': [[
                        [-100.0, 30.0],
                        [-99.0, 30.0],
                        [-99.0, 31.0],
                        [-100.0, 31.0],
                        [-100.0, 30.0],
                    ]],
                },
            }
        ],
    }


def test_write_geojson_handles_empty_outline_collection(tmp_path: Path):
    outlines = DetectionOutlines(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        outlines=[],
    )

    path = outlines.write_geojson(tmp_path)

    assert json.loads(path.read_text()) == {
        'type': 'FeatureCollection',
        'features': [],
    }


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


def make_small_detection_mask(
    mask: list[DetectionComponent] | None = None,
) -> DetectionMask:
    area = AreaDefinition(
        'test-area',
        'Test area',
        'test-area',
        'EPSG:4326',
        2,
        2,
        (0.0, 0.0, 2.0, 2.0),
    )
    return DetectionMask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        area_info=AreaInfo.from_area(area),
        scene_time=SCENE_TIME,
        mask=mask or [],
    )


def test_detection_component_id_and_mask_paths_are_canonical():
    detection_mask = make_small_detection_mask([
        DetectionComponent(component_id=7, pixels=[(0, 1)])
    ])

    assert detection_mask.mask[0].unique_id(detection_mask) == (
        'goes-abi/goes-19/goes-abi-conus/20250102T030405Z/7'
    )
    assert detection_mask.path == Path(
        'detection-masks/goes-abi/goes-19/goes-abi-conus/2025-01-02/'
        '20250102T030405Z.parquet'
    )


def test_detection_mask_converts_components_to_dataframe():
    detection_mask = make_small_detection_mask([
        DetectionComponent(component_id=2, pixels=[(0, 1), (1, 0)]),
        DetectionComponent(component_id=5, pixels=[(1, 1)]),
    ])

    assert detection_mask.to_dataframe().to_dict('records') == [
        {'component_id': 2, 'pixel_x': 0, 'pixel_y': 1},
        {'component_id': 2, 'pixel_x': 1, 'pixel_y': 0},
        {'component_id': 5, 'pixel_x': 1, 'pixel_y': 1},
    ]


def test_detection_mask_fills_components_from_stored_parquet(monkeypatch):
    detection_mask = make_small_detection_mask()
    store = Mock()
    frame = pd.DataFrame({
        'component_id': [2, 2, 5],
        'pixel_x': [0, 1, 1],
        'pixel_y': [1, 0, 1],
    })
    read_parquet = Mock(return_value=frame)
    monkeypatch.setattr(detection_mask_module.pd, 'read_parquet', read_parquet)

    detection_mask.fill_from_store(store)

    assert detection_mask.mask == [
        DetectionComponent(component_id=2, pixels=[(0, 1), (1, 0)]),
        DetectionComponent(component_id=5, pixels=[(1, 1)]),
    ]
    store.retrieve_file.assert_called_once()
    assert store.retrieve_file.call_args.args[0] == detection_mask.path
    assert read_parquet.call_args.args[0].name == 'mask.parquet'


def test_outlines_reject_empty_and_disconnected_components():
    empty = make_small_detection_mask([
        DetectionComponent(component_id=1, pixels=[])
    ])
    disconnected = make_small_detection_mask([
        DetectionComponent(component_id=2, pixels=[(0, 0), (1, 1)])
    ])

    with pytest.raises(ValueError, match='component 1 has no pixels'):
        empty.outlines()
    with pytest.raises(ValueError, match='does not form a single polygon'):
        disconnected.outlines()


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
        area_info=AreaInfo.from_area(area),
        scene_time=SCENE_TIME,
        mask=[DetectionComponent(component_id=1, pixels=[(2, 0)])],
    )

    with pytest.raises(ValueError, match='outside the 2x2 mask area'):
        detection_mask.write_geotiff(tmp_path)
