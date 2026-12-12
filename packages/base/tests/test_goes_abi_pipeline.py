from pathlib import Path
from unittest.mock import Mock

from concord.instruments.goes_abi.pipeline import make_composite


def test_make_composite_uses_default_geotiff_dtype(tmp_path: Path):
    scene = Mock()

    result = make_composite(scene, 'ash', tmp_path)

    assert result == tmp_path / 'ash.tif'
    scene.load.assert_called_once_with(['ash'])
    scene.save_dataset.assert_called_once_with(
        'ash',
        str((tmp_path / 'ash.tif').resolve()),
        writer='geotiff',
        compress='deflate'
    )
