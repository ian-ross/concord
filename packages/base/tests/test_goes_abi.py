from datetime import datetime, timedelta

import xarray as xr
from concord.instruments.goes_abi.grid import ABIGrid


def goes_name(product: str, time: datetime, suffix: str = "file") -> str:
    start_stamp = time.strftime("%Y%j%H%M%S")
    end_stamp = (time + timedelta(minutes=1)).strftime("%Y%j%H%M%S")
    return f"OR_{product}_G19_s{start_stamp}0_e{end_stamp}9_c{end_stamp}9_{suffix}.nc"


def test_abi_grid_uses_projection_metadata_and_scan_angles():
    height = 35_786_023.0
    projection = xr.DataArray(
        0,
        attrs={
            "grid_mapping_name": "geostationary",
            "perspective_point_height": height,
            "longitude_of_projection_origin": -75.0,
            "sweep_angle_axis": "x",
            "semi_major_axis": 6_378_137.0,
            "semi_minor_axis": 6_356_752.31414,
        },
    )
    dataset = xr.Dataset(
        data_vars={"goes_imager_projection": projection},
        coords={"x": [-0.1, 0.1], "y": [0.05, -0.05]},
    )

    grid = ABIGrid(dataset)

    assert grid.shape == (2, 2)
    assert grid.extent == (-0.1 * height, -0.05 * height, 0.1 * height, 0.05 * height)
    assert grid.radius_of_influence == 100_000
    assert grid.crs.to_cf()["grid_mapping_name"] == "geostationary"
