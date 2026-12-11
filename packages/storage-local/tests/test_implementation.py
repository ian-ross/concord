from datetime import date
from typing import cast

import pytest
from concord.enums import Platform, Region, Sensor
from concord.products.scene_list import SceneList as SceneListProduct
from concord.storage.local.implementation import WritableStore
from concord.storage.local.models import Base
from concord.storage.local.models import SceneList as SceneListModel
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.time import TimeList, utc_datetime
from concord.versions import VersionedComponent, Versions
from sqlalchemy import Table, create_engine, func, select
from sqlalchemy.orm import selectinload, sessionmaker


def test_put_stores_scene_list_with_its_versions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(
        engine,
        tables=[
            cast(Table, VersionModel.__table__),
            cast(Table, VersionSetModel.__table__),
            version_set_versions,
            cast(Table, SceneListModel.__table__),
        ],
    )

    store = object.__new__(WritableStore)
    store.session = sessionmaker(engine)
    versions = Versions({
        VersionedComponent.SOFTWARE: "1.2.3",
        VersionedComponent.GOES_DATA_PREPARATION: "4.5.6",
    })
    product = SceneListProduct(
        platform=Platform.GOES_19,
        sensor=Sensor.ABI,
        region=Region.CONCORD_CONUS,
        day=date(2024, 1, 1),
        scene_times=TimeList([utc_datetime(2024, 1, 1)]),
        versions=versions,
    )

    store.put(product)
    store.put(product.model_copy(update={"day": date(2024, 1, 2)}))

    retrieved = store.get(
        SceneListProduct,
        platform=product.platform,
        sensor=product.sensor,
        region=product.region,
        day=product.day,
    )
    assert retrieved.platform == product.platform
    assert retrieved.sensor == product.sensor
    assert retrieved.region == product.region
    assert retrieved.day == product.day
    assert retrieved.scene_times.sequences == product.scene_times.sequences
    assert retrieved.versions == versions

    with pytest.raises(LookupError, match="No SceneList found for "):
        store.get(
            SceneListProduct,
            platform=product.platform,
            sensor=product.sensor,
            region=product.region,
            day=date(2024, 1, 3),
        )

    with store.session() as session:
        stored_scene_lists = session.scalars(
            select(SceneListModel)
            .options(
                selectinload(SceneListModel.version_set).selectinload(
                    VersionSetModel.versions
                )
            )
            .order_by(SceneListModel.day)
        ).all()
        assert len(stored_scene_lists) == 2
        stored = stored_scene_lists[0]
        assert stored.platform == product.platform
        assert stored.sensor == product.sensor
        assert stored.region == product.region
        assert stored.day == product.day
        assert stored.scene_times.sequences == product.scene_times.sequences
        assert stored.versions == versions

        assert stored_scene_lists[0].version_set_id == (
            stored_scene_lists[1].version_set_id
        )
        assert session.scalar(select(func.count(VersionSetModel.id))) == 1
        assert session.scalar(select(func.count(VersionModel.id))) == 2
