import importlib
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from concord.enums import Platform, Region, Sensor
from concord.instruments.goes_abi.pipeline import PipelineInput, pipeline
from concord.products import DetectionMask
from concord.time import TimeList, utc_datetime
from concord.versions import VersionedComponent, Versions

pipeline_module = importlib.import_module('concord.instruments.goes_abi.pipeline')


def make_input(tmp_path: Path) -> PipelineInput:
    scene_time = utc_datetime(2026, 1, 1, 12)
    return PipelineInput(
        tmp_dir=tmp_path,
        platform=Platform.GOES_19,
        scene_time=scene_time,
        conus_scene_times=TimeList([scene_time]),
        full_disk_scene_times=TimeList([scene_time - timedelta(minutes=2)]),
    )


def test_pipeline_rejects_missing_scenes(tmp_path: Path, monkeypatch):
    input_data = make_input(tmp_path)
    current = Mock(return_value=Versions.current())
    monkeypatch.setattr(pipeline_module.Versions, 'current', current)

    with pytest.raises(ValueError, match='No CONUS scene'):
        pipeline(input_data.model_copy(update={'conus_scene_times': TimeList()}))
    current.assert_called_once_with()

    with pytest.raises(ValueError, match='No full disk scene'):
        pipeline(
            input_data.model_copy(update={'full_disk_scene_times': TimeList()}),
            Versions.current(),
        )


def test_pipeline_runs_with_external_operations_mocked(tmp_path: Path, monkeypatch):
    input_data = make_input(tmp_path)
    versions = Versions({
        VersionedComponent.GOES_ABI_DETECTION_MODEL: 'test-model',
        VersionedComponent.BASE_COMPOSITE_NAMES: 'ash,human',
    })
    detector = Mock(return_value=np.zeros((2, 2), dtype=bool))
    monkeypatch.setattr(pipeline_module, 'load_detector', Mock(return_value=detector))
    monkeypatch.setattr(
        pipeline_module,
        'required_channels',
        Mock(return_value={'C13', 'C15'}),
    )
    conus_scene = Mock(name='conus_scene')
    full_disk_scene = Mock(name='full_disk_scene')
    load_scene = Mock(side_effect=[conus_scene, full_disk_scene])
    monkeypatch.setattr(pipeline_module, 'load_goes_abi_scene', load_scene)
    blended_scene = Mock(name='blended_scene')
    lcc_scene = Mock(name='lcc_scene')
    blended_scene.resample.return_value = lcc_scene
    monkeypatch.setattr(
        pipeline_module,
        'blend_scenes',
        Mock(return_value=blended_scene),
    )
    monkeypatch.setattr(
        pipeline_module.Composite,
        'write_geotiff',
        lambda self, scene, directory: directory / f'{self.composite_name}.tif',
    )

    result = pipeline(input_data, versions)

    assert set(result.composites) == {'ash', 'human'}
    assert result.composites['ash'][1] == tmp_path / 'ash.tif'
    assert isinstance(result.detection_mask, DetectionMask)
    assert result.detection_mask.mask == []
    assert result.detection_outlines.outlines == []
    pipeline_module.load_detector.assert_called_once_with(Sensor.ABI, versions)
    pipeline_module.required_channels.assert_called_once_with(Sensor.ABI, versions)
    assert load_scene.call_args_list[0].kwargs == {
        'platform': Platform.GOES_19,
        'region': Region.GOES_ABI_CONUS,
        'scene_time': input_data.scene_time,
        'channels': {'C13', 'C15'},
        'tmp_dir': tmp_path,
    }
    assert load_scene.call_args_list[1].kwargs['region'] is Region.GOES_ABI_FULL_DISK
    blended_scene.resample.assert_called_once_with(
        pipeline_module.LCC_GRID.area,
        resampler='gradient_search',
    )
    detector.assert_called_once_with(lcc_scene)
