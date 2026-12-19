from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import cast

import pytest
from concord import products
from concord.enums import Platform, Region, Sensor
from concord.storage.local.implementation import WritableStore
from concord.storage.local.models import Base
from concord.storage.local.models import DetectionOutline as DetectionOutlineModel
from concord.storage.local.models import DetectionOutlines as DetectionOutlinesModel
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.versions import VersionedComponent, Versions
from shapely import Polygon
from sqlalchemy import Engine, Table, delete, func, select
from sqlalchemy.orm import sessionmaker

SCENE_TIME = datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC)

MODEL_TABLES: Sequence[Table] = (
    cast(Table, VersionModel.__table__),
    cast(Table, VersionSetModel.__table__),
    version_set_versions,
    cast(Table, DetectionOutlinesModel.__table__),
    cast(Table, DetectionOutlineModel.__table__),
)


@pytest.fixture
def postgis_engine(postgres_engine: Engine) -> Engine:
    with postgres_engine.connect() as connection:
        postgis_version = connection.exec_driver_sql(
            "SELECT extversion FROM pg_extension WHERE extname = 'postgis'"
        ).scalar_one_or_none()
    if postgis_version is None:
        pytest.skip("The test database does not have PostGIS installed")

    Base.metadata.create_all(postgres_engine, tables=MODEL_TABLES)
    return postgres_engine


def _make_product(
    outlines: list[products.DetectionOutline],
    *,
    scene_time: datetime = SCENE_TIME,
) -> products.DetectionOutlines:
    return products.DetectionOutlines(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=scene_time,
        outlines=outlines,
        versions=Versions({VersionedComponent.SOFTWARE: "1.2.3"}),
    )


def _make_store(engine: Engine) -> WritableStore:
    store = object.__new__(WritableStore)
    store.session = sessionmaker(engine)
    return store


def test_detection_outlines_find_builds_query():
    product = _make_product([])

    assert DetectionOutlinesModel.find(product).whereclause is not None


def test_detection_outlines_model_round_trip():
    geometry = Polygon(
        [
            (-100.0, 30.0),
            (-99.0, 30.0),
            (-99.0, 31.0),
            (-100.0, 31.0),
        ]
    )
    product = _make_product(
        [products.DetectionOutline(component_id=7, geometry=geometry)]
    )
    version_set = VersionSetModel(
        contents_key=VersionSetModel.calc_contents_key(product.versions),
        versions=[
            VersionModel(
                component=VersionedComponent.SOFTWARE,
                version="1.2.3",
            )
        ],
    )

    row = DetectionOutlinesModel.from_data_product(product, version_set)
    restored = row.to_data_product()

    assert row.outlines[0].detection_outlines is row
    assert restored.platform == product.platform
    assert restored.sensor == product.sensor
    assert restored.region == product.region
    assert restored.scene_time == product.scene_time
    assert restored.versions == product.versions
    assert restored.outlines[0].component_id == 7
    assert restored.outlines[0].geometry.equals(geometry)


def test_put_and_get_detection_outlines_round_trip(postgis_engine: Engine):
    geometries = {
        3: Polygon(
            [
                (-110.0, 35.0),
                (-109.0, 35.0),
                (-109.0, 36.0),
                (-110.0, 36.0),
            ]
        ),
        7: Polygon(
            [
                (-100.0, 30.0),
                (-99.0, 30.0),
                (-99.0, 31.0),
                (-100.0, 31.0),
            ]
        ),
    }
    product = _make_product(
        [
            products.DetectionOutline(component_id=7, geometry=geometries[7]),
            products.DetectionOutline(component_id=3, geometry=geometries[3]),
        ],
        scene_time=SCENE_TIME,
    )
    store = _make_store(postgis_engine)

    store.put(product)
    restored = store.get(
        products.DetectionOutlines,
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
        scene_time=product.scene_time,
    )

    assert restored.platform == product.platform
    assert restored.sensor == product.sensor
    assert restored.region == product.region
    assert restored.scene_time == product.scene_time
    assert restored.versions == product.versions
    assert [outline.component_id for outline in restored.outlines] == [3, 7]
    for outline in restored.outlines:
        assert outline.geometry.equals(geometries[outline.component_id])

    with store.session() as session:
        assert session.scalar(select(func.count(DetectionOutlinesModel.id))) == 1
        assert (
            session.scalar(select(func.count(DetectionOutlineModel.component_id))) == 2
        )


def test_parallel_puts_share_versions_and_version_set(postgis_engine: Engine):
    worker_count = 8
    barrier = Barrier(worker_count)

    def put_product(index: int) -> None:
        product = _make_product(
            [],
            scene_time=SCENE_TIME + timedelta(seconds=index),
        )
        barrier.wait()
        _make_store(postgis_engine).put(product)

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        list(executor.map(put_product, range(worker_count)))

    with _make_store(postgis_engine).session() as session:
        assert session.scalar(select(func.count(VersionModel.id))) == 1
        assert session.scalar(select(func.count(VersionSetModel.id))) == 1
        assert (
            session.scalar(select(func.count(DetectionOutlinesModel.id)))
            == worker_count
        )


def test_put_and_get_empty_detection_outline_collection(postgis_engine: Engine):
    product = _make_product(
        [], scene_time=datetime(2025, 1, 2, 3, 5, 5, tzinfo=UTC)
    )
    store = _make_store(postgis_engine)

    store.put(product)
    restored = store.get(
        products.DetectionOutlines,
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
        scene_time=product.scene_time,
    )

    assert restored.outlines == []


def test_deleting_parent_cascades_to_detection_outline_rows(
    postgis_engine: Engine,
):
    product = _make_product(
        [
            products.DetectionOutline(
                component_id=1,
                geometry=Polygon(
                    [
                        (-100.0, 30.0),
                        (-99.0, 30.0),
                        (-99.0, 31.0),
                        (-100.0, 31.0),
                    ]
                ),
            )
        ],
        scene_time=SCENE_TIME,
    )
    store = _make_store(postgis_engine)
    store.put(product)

    with store.session.begin() as session:
        session.execute(delete(DetectionOutlinesModel))

    with store.session() as session:
        assert session.scalar(select(func.count(DetectionOutlinesModel.id))) == 0
        assert (
            session.scalar(select(func.count(DetectionOutlineModel.component_id))) == 0
        )
