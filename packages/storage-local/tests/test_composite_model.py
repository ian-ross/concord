from concord import products
from concord.enums import Platform, Sensor
from concord.storage.local.models import Composite, Version, VersionSet
from concord.time import utc_datetime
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


def test_composite_model_converts_products_and_builds_queries():
    product = products.Composite(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        scene_time=SCENE_TIME,
        composite_name='ash',
        versions=Versions({VersionedComponent.SOFTWARE: '1.2.3'}),
    )
    row = Composite.from_data_product(product, version_set())

    restored = row.to_data_product()

    assert restored == product
    assert Composite.for_data_product(product).whereclause is not None
    assert Composite.find(product).whereclause is not None
    assert Composite.get(
        platform=product.platform,
        sensor=product.sensor,
        scene_time=product.scene_time,
        composite_name=product.composite_name,
    ).whereclause is not None
