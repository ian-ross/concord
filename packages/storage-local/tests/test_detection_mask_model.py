import numpy as np
from concord import products
from concord.enums import Platform, Region, Sensor
from concord.storage.local.models import DetectionMask, Version, VersionSet
from concord.time import utc_datetime
from concord.versions import VersionedComponent, Versions
from pyresample.geometry import AreaDefinition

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


def test_detection_mask_model_converts_products_and_builds_queries():
    area = AreaDefinition(
        'area',
        'Area',
        'area',
        'EPSG:4326',
        2,
        2,
        (0.0, 0.0, 2.0, 2.0),
    )
    product = products.DetectionMask.from_mask(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=SCENE_TIME,
        mask=np.zeros((2, 2), dtype=bool),
        area=area,
    ).model_copy(update={
        'versions': Versions({VersionedComponent.SOFTWARE: '1.2.3'})
    })
    row = DetectionMask.from_data_product(product, version_set())

    restored = row.to_data_product()

    assert restored.platform == product.platform
    assert restored.area_info == product.area_info
    assert restored.versions == product.versions
    assert DetectionMask.find(product).whereclause is not None
    assert DetectionMask.get(
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
        scene_time=product.scene_time,
    ).whereclause is not None
