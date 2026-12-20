from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from concord.dependencies import provide
from concord.enums import Platform, Region
from concord.instruments.transits import TransitFinder
from concord.instruments.viirs import data
from concord.services import LAADSClient
from concord.time import utc_datetime


def transit(start: datetime, end: datetime):
    return SimpleNamespace(
        enter=SimpleNamespace(time=start),
        leave=SimpleNamespace(time=end),
    )


def granule(product: str, time: str) -> str:
    return f"{product}.A2026001.{time}.002.example.nc"


@pytest.mark.parametrize(
    ("platform", "channels", "expected_products"),
    [
        (
            Platform.NOAA_20,
            {"M14", "M15"},
            {"VJ102MOD", "VJ103MOD"},
        ),
        (
            Platform.NOAA_21,
            {"I01"},
            {"VJ202IMG", "VJ203IMG"},
        ),
        (
            Platform.SUOMI_NPP,
            {"M16", "I05"},
            {"VNP02MOD", "VNP03MOD", "VNP02IMG", "VNP03IMG"},
        ),
    ],
)
def test_list_scenes_queries_products_for_requested_channel_types(
    platform: Platform,
    channels: set[str],
    expected_products: set[str],
):
    day = date(2026, 1, 1)
    day_start = utc_datetime(2026, 1, 1)
    enter = day_start + timedelta(hours=1)
    leave = enter + timedelta(minutes=10)
    transit_finder = Mock(return_value=[transit(enter, leave)])
    laads = Mock()
    laads.list_granules.side_effect = lambda product, **kwargs: [
        granule(product, "0110"),
        granule(product, "0105"),
    ]

    with provide({TransitFinder: transit_finder, LAADSClient: laads}):
        result = data.list_scenes(
            platform,
            Region.CONCORD_CONUS,
            day,
            channels,
        )

    assert list(result) == [
        utc_datetime(2026, 1, 1, 1, 5),
        utc_datetime(2026, 1, 1, 1, 10),
    ]
    transit_finder.assert_called_once_with(
        platform,
        day_start,
        day_start + timedelta(days=1),
        Region.CONCORD_CONUS.extent,
    )
    assert {call.args[0] for call in laads.list_granules.call_args_list} == (
        expected_products
    )
    assert all(
        call.kwargs == {"start": enter, "end": leave}
        for call in laads.list_granules.call_args_list
    )


def test_list_scenes_queries_each_transit_and_deduplicates_times():
    day = date(2026, 1, 1)
    first_start = utc_datetime(2026, 1, 1, 1)
    second_start = utc_datetime(2026, 1, 1, 2)
    transits = [
        transit(first_start, first_start + timedelta(minutes=10)),
        transit(second_start, second_start + timedelta(minutes=10)),
    ]
    transit_finder = Mock(return_value=transits)
    laads = Mock()
    laads.list_granules.side_effect = lambda product, **kwargs: [
        granule(product, "0130")
    ]

    result = data.list_scenes(
        Platform.SUOMI_NPP,
        Region.CONCORD_CONUS,
        day,
        {"M14"},
        transit_finder,
        laads,
    )

    assert list(result) == [utc_datetime(2026, 1, 1, 1, 30)]
    assert laads.list_granules.call_count == 4


def test_list_scenes_warns_when_data_and_navigation_times_differ(caplog):
    transit_finder = Mock(
        return_value=[
            transit(
                utc_datetime(2026, 1, 1, 1),
                utc_datetime(2026, 1, 1, 1, 10),
            )
        ]
    )
    laads = Mock()
    laads.list_granules.side_effect = lambda product, **kwargs: (
        [granule(product, "0105"), granule(product, "0108")]
        if product == "VNP02MOD"
        else [granule(product, "0105")]
    )

    result = data.list_scenes(
        Platform.SUOMI_NPP,
        Region.CONCORD_CONUS,
        date(2026, 1, 1),
        {"M14"},
        transit_finder,
        laads,
    )

    assert list(result) == [
        utc_datetime(2026, 1, 1, 1, 5),
        utc_datetime(2026, 1, 1, 1, 8),
    ]
    assert "Mismatched data and navigation granules" in caplog.text


@pytest.mark.parametrize(
    ("platform", "region", "message"),
    [
        (Platform.GOES_19, Region.CONCORD_CONUS, "Unsupported platform"),
        (Platform.SUOMI_NPP, Region.GOES_ABI_CONUS, "Unsupported region"),
    ],
)
def test_list_scenes_rejects_unsupported_inputs(platform, region, message):
    with pytest.raises(ValueError, match=message):
        data.list_scenes(
            platform,
            region,
            date(2026, 1, 1),
            {"M14"},
            Mock(),
            Mock(),
        )


def test_viirs_scene_time_parses_acquisition_time():
    result = data._viirs_scene_time(
        "VNP02MOD.A2024034.1718.002.2024035101151.nc"
    )

    assert result == datetime(2024, 2, 3, 17, 18, tzinfo=UTC)
