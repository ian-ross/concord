from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from concord.enums import Platform, Region
from concord.instruments.goes_abi import data
from concord.time import utc_datetime


def goes_filename(channel: str, stamp: str, suffix: str = "x") -> str:
    return f"bucket/path/OR_ABI-L1b-RadC-M6{channel}_G19_s{stamp}_e{stamp}_{suffix}.nc"


def test_list_scenes_intersects_channel_times_and_ignores_non_netcdf():
    common = "20260010000000"
    only_c13 = "20260010010000"
    only_c15 = "20260010020000"

    def glob(pattern: str):
        if "/00/" not in pattern:
            return []
        if "M6C13" in pattern:
            return [
                goes_filename("C13", common),
                goes_filename("C13", only_c13),
                "bucket/path/metadata.txt",
            ]
        if "M6C15" in pattern:
            return [
                goes_filename("C15", common),
                goes_filename("C15", only_c15),
            ]
        return []

    s3 = Mock()
    s3.glob.side_effect = glob

    result = data.list_scenes(
        Platform.GOES_19,
        Region.GOES_ABI_CONUS,
        date(2026, 1, 1),
        {"C13", "C15"},
        s3,
    )

    assert list(result) == [utc_datetime(2026, 1, 1)]


@pytest.mark.parametrize(
    ("platform", "region", "message"),
    [
        (Platform.GOES_18, Region.GOES_ABI_CONUS, "Unsupported platform"),
        (Platform.GOES_19, Region.CONCORD_CONUS, "Unsupported region"),
    ],
)
def test_list_scenes_rejects_unsupported_inputs(platform, region, message):
    with pytest.raises(ValueError, match=message):
        data.list_scenes(
            platform,
            region,
            date(2026, 1, 1),
            {"C13"},
            Mock(),
        )


def test_bucket_and_variable_names_validate_inputs():
    assert data._s3_bucket(Platform.GOES_19) == "noaa-goes19"
    assert data._s3_bucket(Platform.GOES_18) == "noaa-goes18"
    assert data._var_name(Region.GOES_ABI_CONUS) == "ABI-L1b-RadC"
    assert data._var_name(Region.GOES_ABI_FULL_DISK) == "ABI-L1b-RadF"

    with pytest.raises(ValueError, match="Unsupported platform"):
        data._s3_bucket(Platform.NOAA_20)
    with pytest.raises(ValueError, match="Unsupported region"):
        data._var_name(Region.CONCORD_CONUS)


def test_load_goes_abi_scene_builds_cached_s3_patterns(tmp_path: Path, monkeypatch):
    scene_constructor = Mock(return_value=Mock(name="scene"))
    monkeypatch.setattr(data, "Scene", scene_constructor)
    scene_time = datetime(2026, 2, 3, 4, 5, 6, 700_000, tzinfo=UTC)

    result = data.load_goes_abi_scene(
        Platform.GOES_19,
        Region.GOES_ABI_FULL_DISK,
        scene_time,
        {"C13", "C15"},
        tmp_path,
    )

    assert result is scene_constructor.return_value
    kwargs = scene_constructor.call_args.kwargs
    assert kwargs["reader"] == "abi_l1b"
    assert set(kwargs["filenames"]) == {
        (
            "simplecache::s3://noaa-goes19/ABI-L1b-RadF/2026/034/04/"
            "OR_ABI-L1b-RadF-M6C13_*_s20260340405067_*.nc"
        ),
        (
            "simplecache::s3://noaa-goes19/ABI-L1b-RadF/2026/034/04/"
            "OR_ABI-L1b-RadF-M6C15_*_s20260340405067_*.nc"
        ),
    }
    assert kwargs["reader_kwargs"] == {
        "clip_negative_radiances": True,
        "storage_options": {
            "s3": {"anon": True},
            "simplecache": {"cache_storage": str(tmp_path / "satpy-cache")},
        },
    }


def test_goes_scene_start_time_parses_start_marker():
    result = data._goes_scene_start_time(
        "OR_ABI-L1b-RadC-M6C13_G19_s20260341234567_e20260341235000_c.nc"
    )

    assert result == datetime(2026, 2, 3, 12, 34, 56, 700_000, tzinfo=UTC)
