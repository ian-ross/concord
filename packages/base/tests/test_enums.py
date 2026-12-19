from concord.enums import Platform, Region, Sensor
from concord.extent import Extent


def test_path_values_normalize_spaces_and_case():
    assert Platform.SUOMI_NPP.path_value == 'suomi-npp'
    assert Sensor.ABI.path_value == 'goes-abi'


def test_region_extents_return_expected_bounds():
    assert Region.CONCORD_CONUS.extent == Extent(
        north=60.0,
        south=0.0,
        east=-50.0,
        west=-140.0,
    )
    assert Region.GOES_ABI_CONUS.extent.north == 56.76
    assert Region.GOES_ABI_FULL_DISK.extent.south == -81.33
