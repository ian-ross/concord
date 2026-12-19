from datetime import date

from concord import products
from concord.enums import Platform, Region, Sensor
from concord.storage.local.models import SceneList, Version, VersionSet
from concord.time import TimeList, utc_datetime
from concord.versions import VersionedComponent, Versions

SCENE_TIME = utc_datetime(2025, 1, 2, 3, 4, 5)


def version_set() -> VersionSet:
    return VersionSet(
        contents_key='key',
        versions=[
            Version(
                component=VersionedComponent.SOFTWARE,
                version='1.2.3',
            )
        ],
    )


def test_scene_list_model_converts_products_and_builds_all_queries():
    product = products.SceneList(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        day=date(2025, 1, 2),
        scene_times=TimeList([SCENE_TIME]),
        versions=Versions({VersionedComponent.SOFTWARE: '1.2.3'}),
    )
    row = SceneList.from_data_product(product, version_set())

    restored = row.to_data_product()

    assert restored == product
    assert SceneList.find(product).whereclause is not None
    assert SceneList.get(
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
        day=product.day,
    ).whereclause is not None
    assert SceneList.available_days(
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
    ).whereclause is not None
    assert SceneList.available_days(
        date(2025, 1, 1),
        date(2025, 1, 31),
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
    ).whereclause is not None
