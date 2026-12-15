from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

from concord.enums import Platform, Sensor
from concord.products.composite import Composite


def test_write_geotiff_creates_cloud_optimized_geotiff(tmp_path: Path):
    scene = Mock()
    composite = Composite(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        scene_time=datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC),
        composite_name='ash',
    )

    with patch('concord.products.composite.copy') as copy:
        result = composite.write_geotiff(scene, tmp_path)

    assert result == tmp_path / 'ash.tif'
    scene.load.assert_called_once_with(['ash'])
    save_args, save_kwargs = scene.save_dataset.call_args
    source_path = Path(save_args[1])
    assert save_args[0] == 'ash'
    assert source_path.name == 'ash.tif'
    assert source_path.parent.parent == tmp_path
    assert save_kwargs == {
        'writer': 'geotiff',
        'compress': 'deflate',
    }
    copy.assert_called_once_with(
        str(source_path),
        str(tmp_path / 'ash.tif'),
        driver='COG',
        COMPRESS='ZSTD',
        BLOCKSIZE=512,
    )
