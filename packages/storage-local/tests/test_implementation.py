from datetime import date
from pathlib import Path
from typing import cast

import pytest
from concord.config import SystemConfig
from concord.enums import Platform, Region, Sensor
from concord.products.scene_list import SceneList as SceneListProduct
from concord.storage.local.implementation import Store, WritableStore
from concord.storage.local.models import Base
from concord.storage.local.models import SceneList as SceneListModel
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.time import TimeList, utc_datetime
from concord.versions import VersionedComponent, Versions
from sqlalchemy import Engine, Table, func, select
from sqlalchemy.orm import selectinload, sessionmaker


def make_system_config(file_root: Path) -> SystemConfig:
    return SystemConfig(
        tmp_dir=file_root.parent / "tmp",
        storage={
            "api": {
                "api_url": "http://localhost:7777/api/v1",
                "api_token": "api-secret",
            },
            "local": {
                "file_root": file_root,
                "db_host": "database.example.com",
                "db_port": 5433,
                "db_user": "database-user",
                "db_password": "database-secret",
                "db_database": "database-name",
            },
        },
        workflows={"hatchet_db_password": "hatchet-secret"},
        services={
            "space_track": {
                "login": "iross@mit.edu",
                "password": "space-track-secret",
            },
            "laads": {"token": "laads-secret"},
            "gmn": {"token": "gmn-secret"},
        },
    )


def test_store_uses_system_config_directly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    config = make_system_config(tmp_path / "store")
    monkeypatch.setattr(Store, "_ensure_db", lambda self: None)

    store = Store(config)

    assert store.config is config
    assert store.file_root == config.storage.local.file_root
    assert store.config.storage.local.db_url.render_as_string(hide_password=False) == (
        "postgresql://database-user:database-secret@"
        "database.example.com:5433/database-name"
    )


def test_version_set_contents_key_is_independent_of_mapping_order():
    first = Versions({
        VersionedComponent.SOFTWARE: "1.2.3",
        VersionedComponent.GOES_DATA_PREPARATION: "4.5.6",
    })
    second = Versions(dict(reversed(list(first.items()))))

    assert VersionSetModel.calc_contents_key(
        first
    ) == VersionSetModel.calc_contents_key(second)


def test_put_stores_scene_list_with_its_versions(postgres_engine: Engine):
    Base.metadata.create_all(
        postgres_engine,
        tables=[
            cast(Table, VersionModel.__table__),
            cast(Table, VersionSetModel.__table__),
            version_set_versions,
            cast(Table, SceneListModel.__table__),
        ],
    )

    store = object.__new__(WritableStore)
    store.session = sessionmaker(postgres_engine)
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
        assert stored.version_set.contents_key == (
            VersionSetModel.calc_contents_key(versions)
        )

        assert stored_scene_lists[0].version_set_id == (
            stored_scene_lists[1].version_set_id
        )
        assert session.scalar(select(func.count(VersionSetModel.id))) == 1
        assert session.scalar(select(func.count(VersionModel.id))) == 2


def test_retrieve_file_copies_file_and_creates_parent_directories(tmp_path):
    file_root = tmp_path / "store"
    stored_file = file_root / "scenes" / "2024" / "scene.bin"
    stored_file.parent.mkdir(parents=True)
    stored_file.write_bytes(b"stored scene data")

    store = object.__new__(Store)
    store.file_root = file_root
    local_file = tmp_path / "downloads" / "scene.bin"

    store.retrieve_file(Path("scenes/2024/scene.bin"), local_file)

    assert local_file.read_bytes() == b"stored scene data"


def test_retrieve_file_raises_when_store_path_does_not_exist(tmp_path):
    store = object.__new__(Store)
    store.file_root = tmp_path / "store"

    with pytest.raises(FileNotFoundError, match="Store path .* does not exist"):
        store.retrieve_file(Path("missing.bin"), tmp_path / "download.bin")


def test_save_file_copies_file_and_creates_store_directories(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)
    local_file = tmp_path / "upload.bin"
    local_file.write_bytes(b"local scene data")

    store = object.__new__(WritableStore)
    store.file_root = tmp_path / "store"

    store.save_file(local_file, Path("scenes/2024/scene.bin"))

    stored_file = store.file_root / "scenes" / "2024" / "scene.bin"
    assert stored_file.read_bytes() == b"local scene data"


def test_save_file_raises_when_local_path_does_not_exist(tmp_path):
    store = object.__new__(WritableStore)
    store.file_root = tmp_path / "store"

    missing_file = tmp_path / "missing.bin"
    with pytest.raises(FileNotFoundError, match="Local path .* does not exist"):
        store.save_file(missing_file, Path("scene.bin"))
