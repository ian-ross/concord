import json

import numpy as np
import pytest
from concord.extent import Extent
from pydantic import BaseModel, ValidationError


class ExtentModel(BaseModel):
    extent: Extent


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
    with pytest.raises(ValidationError, match=message):
        Extent(**kwargs)


def test_extent_derives_longitude_properties():
    date_line_extent = Extent(north=20, south=10, east=-170, west=170)
    global_extent = Extent(north=20, south=10, east=180, west=-180)

    assert not date_line_extent.all_longitudes
    assert date_line_extent.longitude_width == 20
    assert global_extent.all_longitudes
    assert global_extent.longitude_width == 360


def test_extent_contains_scalar_and_array_points():
    extent = Extent(north=20, south=10, east=-170, west=170)

    assert extent.contains(15, 175)
    assert extent.contains(15, -175)
    assert not extent.contains(15, 0)

    result = extent.contains(
        np.array([10, 15, 20, 30]),
        np.array([170, -175, 0, 175]),
    )
    np.testing.assert_array_equal(result, [True, True, False, False])


def test_extent_serializes_only_explicit_bounds():
    extent = Extent(north=20, south=10, east=-170, west=170)
    expected = {
        "north": 20.0,
        "south": 10.0,
        "east": -170.0,
        "west": 170.0,
    }

    assert extent.model_dump() == expected
    assert json.loads(extent.model_dump_json()) == expected
    assert "all_longitudes" not in Extent.model_json_schema()["properties"]
    assert "longitude_width" not in Extent.model_json_schema()["properties"]


def test_extent_nested_serialization_omits_derived_properties():
    model = ExtentModel.model_validate({
        "extent": {
            "north": 20,
            "south": 10,
            "east": -170,
            "west": 170,
        }
    })

    assert model.model_dump() == {
        "extent": {
            "north": 20.0,
            "south": 10.0,
            "east": -170.0,
            "west": 170.0,
        }
    }
