import numpy as np
import pytest
from concord.extent import Extent


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"north": 20, "south": -91, "east": 10, "west": -10}, "south latitude"),
        ({"north": 91, "south": 0, "east": 10, "west": -10}, "north latitude"),
        ({"north": 10, "south": 10, "east": 20, "west": 0}, "below north"),
        ({"north": 10, "south": 0, "east": 20, "west": -181}, "west longitude"),
        ({"north": 10, "south": 0, "east": 181, "west": 0}, "east longitude"),
        ({"north": 10, "south": 0, "east": 20, "west": 20}, "nonzero longitude"),
    ],
)
def test_extent_rejects_invalid_bounds(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Extent(**kwargs)


def test_extent_contains_scalar_points_including_edges():
    extent = Extent(north=20, south=10, east=40, west=30)

    assert extent.contains(10, 30)
    assert extent.contains(20, 40)
    assert extent.contains(15, 35)
    assert not extent.contains(9.9, 35)
    assert not extent.contains(15, 40.1)
    assert extent.longitude_width == 10
    assert not extent.all_longitudes


def test_extent_crosses_the_date_line():
    extent = Extent(north=20, south=10, east=-170, west=170)

    assert extent.longitude_width == 20
    assert extent.contains(15, 175)
    assert extent.contains(15, -175)
    assert not extent.contains(15, 0)


def test_extent_can_cover_all_longitudes():
    extent = Extent(north=20, south=10, east=180, west=-180)

    assert extent.all_longitudes
    assert extent.longitude_width == 360
    assert extent.contains(15, -50_000)
    assert not extent.contains(30, 0)


def test_extent_contains_numpy_arrays():
    extent = Extent(north=20, south=10, east=-170, west=170)
    latitudes = np.array([10, 15, 20, 30])
    longitudes = np.array([170, -175, 0, 175])

    result = extent.contains(latitudes, longitudes)

    np.testing.assert_array_equal(result, [True, True, False, False])


def test_extent_requires_matching_scalar_or_array_inputs():
    extent = Extent(north=20, south=10, east=40, west=30)

    with pytest.raises(ValueError, match="both be scalars or both be numpy arrays"):
        extent.contains(np.array([15]), 35)


def test_extent_formats_and_handles_global_numpy_coordinates():
    regional = Extent(north=20, south=10, east=40, west=30)
    global_extent = Extent(north=20, south=10, east=180, west=-180)

    assert str(regional) == "10.00:20.00,30.00:40.00"
    assert str(global_extent) == "10.00:20.00,ALL"
    np.testing.assert_array_equal(
        global_extent.contains(
            np.array([10.0, 15.0, 21.0]),
            np.array([-10_000.0, 10_000.0, 0.0]),
        ),
        [True, True, False],
    )
