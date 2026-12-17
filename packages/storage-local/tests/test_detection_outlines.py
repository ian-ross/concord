import os
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest
from concord import products
from concord.config import SystemConfig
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
from sqlalchemy import Engine, Table, create_engine, delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

SCENE_TIME = datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC)
DATABASE_SCENE_TIME = SCENE_TIME.replace(tzinfo=None)

MODEL_TABLES: Sequence[Table] = (
    cast(Table, VersionModel.__table__),
    cast(Table, VersionSetModel.__table__),
    version_set_versions,
    cast(Table, DetectionOutlinesModel.__table__),
    cast(Table, DetectionOutlineModel.__table__),
)


def _database_url():
    if url := os.environ.get("CONCORD_TEST_DATABASE_URL"):
        return url

    config_path = os.environ.get("CONCORD_CONFIG")
    if config_path is None:
        pytest.skip(
            "Set CONCORD_TEST_DATABASE_URL or CONCORD_CONFIG to run PostGIS tests"
        )

    config = SystemConfig.from_toml(Path(config_path))
    return config.storage.local.db_url


@pytest.fixture
def postgis_engine() -> Iterator[Engine]:
    database_url = _database_url()
    admin_engine = create_engine(database_url)

    try:
        with admin_engine.connect() as connection:
            postgis_version = connection.exec_driver_sql(
                "SELECT extversion FROM pg_extension WHERE extname = 'postgis'"
            ).scalar_one_or_none()
    except SQLAlchemyError as error:
        admin_engine.dispose()
        pytest.skip(f"PostgreSQL is not available: {error}")

    if postgis_version is None:
        admin_engine.dispose()
        pytest.skip("The test database does not have PostGIS installed")

    schema = f"concord_test_{uuid4().hex}"
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')

    base_engine = create_engine(database_url)
    engine = base_engine.execution_options(schema_translate_map={None: schema})

    try:
        Base.metadata.create_all(engine, tables=MODEL_TABLES)
        yield engine
    finally:
        base_engine.dispose()
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin_engine.dispose()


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
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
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
        scene_time=DATABASE_SCENE_TIME,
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


def test_put_and_get_empty_detection_outline_collection(postgis_engine: Engine):
    product = _make_product(
        [], scene_time=datetime(2025, 1, 2, 3, 5, 5, tzinfo=UTC).replace(tzinfo=None)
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
        scene_time=DATABASE_SCENE_TIME,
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
