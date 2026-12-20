from datetime import date
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock, Mock

import pytest
from alembic.script import ScriptDirectory
from concord.config import SystemConfig
from concord.enums import Platform, Region, Sensor
from concord.products.base import DataProduct
from concord.products.scene_list import SceneList as SceneListProduct
from concord.storage.local import implementation as implementation_module
from concord.storage.local.implementation import DB_MODELS, Store, WritableStore
from concord.storage.local.models import Base
from concord.storage.local.models import SceneList as SceneListModel
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.time import TimeList, utc_datetime
from concord.versions import VersionedComponent, Versions
from sqlalchemy import Engine, Table, create_engine, func, select
from sqlalchemy.orm import selectinload, sessionmaker


def application_migration_heads() -> list[str]:
    return sorted(
        ScriptDirectory(implementation_module.MIGRATIONS_PATH).get_heads()
    )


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


def test_store_rejects_a_file_as_file_root(tmp_path):
    path = tmp_path / "not-a-directory"
    path.write_text("content")
    store = object.__new__(Store)
    store.file_root = path

    with pytest.raises(ValueError, match="exists and is not a directory"):
        store._ensure_file_root()


def test_store_creates_missing_file_root(tmp_path):
    store = object.__new__(Store)
    store.file_root = tmp_path / "parent" / "store"

    store._ensure_file_root()

    assert store.file_root.is_dir()


def test_store_initializes_database_factory(monkeypatch, tmp_path):
    config = make_system_config(tmp_path / "store")
    connection = Mock()
    connection_context = MagicMock()
    connection_context.__enter__.return_value = connection
    engine = Mock()
    engine.connect.return_value = connection_context
    session_factory = object()
    create_engine_mock = Mock(return_value=engine)
    sessionmaker_mock = Mock(return_value=session_factory)
    monkeypatch.setattr(
        implementation_module,
        "create_engine",
        create_engine_mock,
    )
    monkeypatch.setattr(
        implementation_module,
        "sessionmaker",
        sessionmaker_mock,
    )
    store = object.__new__(Store)
    store.config = config
    store._ensure_db_migrations = Mock()

    store._ensure_db()

    assert store.engine is engine
    assert store.session is session_factory
    create_engine_mock.assert_called_once_with(
        config.storage.local.db_url,
        pool_pre_ping=True,
    )
    engine.connect.assert_called_once_with()
    connection.exec_driver_sql.assert_called_once_with("SELECT 1")
    store._ensure_db_migrations.assert_called_once_with(connection)
    sessionmaker_mock.assert_called_once_with(engine)


def test_store_propagates_database_initialization_errors(monkeypatch, tmp_path):
    config = make_system_config(tmp_path / "store")
    monkeypatch.setattr(
        implementation_module,
        "create_engine",
        Mock(side_effect=RuntimeError("database unavailable")),
    )
    store = object.__new__(Store)
    store.config = config

    with pytest.raises(RuntimeError, match="database unavailable"):
        store._ensure_db()


def test_store_checks_database_connection_and_disposes_failed_engine(
    monkeypatch,
    tmp_path,
):
    config = make_system_config(tmp_path / "store")
    engine = Mock()
    engine.connect.side_effect = RuntimeError("database unavailable")
    monkeypatch.setattr(
        implementation_module,
        "create_engine",
        Mock(return_value=engine),
    )
    store = object.__new__(Store)
    store.config = config

    with pytest.raises(RuntimeError, match="database unavailable"):
        store._ensure_db()

    engine.dispose.assert_called_once_with()
    assert not hasattr(store, "engine")
    assert not hasattr(store, "session")


def test_store_accepts_database_at_application_migration_heads():
    engine = create_engine("sqlite://")
    store = object.__new__(Store)

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE alembic_version "
            "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
        )
        connection.exec_driver_sql(
            "INSERT INTO alembic_version (version_num) VALUES (?)",
            [(head,) for head in application_migration_heads()],
        )
        store._ensure_db_migrations(connection)


def test_store_rejects_database_without_migrations():
    engine = create_engine("sqlite://")
    store = object.__new__(Store)
    expected_heads = ", ".join(application_migration_heads())

    with engine.connect() as connection, pytest.raises(
        RuntimeError,
        match=f"database: <none>; application: {expected_heads}",
    ):
        store._ensure_db_migrations(connection)


def test_store_rejects_database_at_unknown_migration_revision():
    engine = create_engine("sqlite://")
    store = object.__new__(Store)
    expected_heads = ", ".join(application_migration_heads())

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE alembic_version "
            "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
        )
        connection.exec_driver_sql(
            "INSERT INTO alembic_version (version_num) VALUES (?)",
            ("unknown",),
        )
        with pytest.raises(
            RuntimeError,
            match=f"database: unknown; application: {expected_heads}",
        ):
            store._ensure_db_migrations(connection)


class UnsupportedProduct(DataProduct):
    pass


def test_store_operations_reject_unsupported_products():
    store = object.__new__(WritableStore)
    product = UnsupportedProduct(versions=Versions({}))

    with pytest.raises(TypeError, match="Unsupported data product"):
        store.get(UnsupportedProduct)
    with pytest.raises(TypeError, match="Unsupported data product"):
        store.available_days(cast(DataProduct, UnsupportedProduct))
    with pytest.raises(TypeError, match="Unsupported data product"):
        store.get_by_id(UnsupportedProduct, 1)
    with pytest.raises(TypeError, match="Unsupported data product"):
        store.put(product)
    with pytest.raises(TypeError, match="Unsupported data product"):
        store.delete(product)


def test_delete_file_handles_present_and_missing_files(tmp_path):
    store = object.__new__(WritableStore)
    store.file_root = tmp_path
    path = tmp_path / "file.bin"
    path.write_bytes(b"data")

    store.delete_file(Path("file.bin"))
    assert not path.exists()
    store.delete_file(Path("file.bin"), error_ok=True)
    with pytest.raises(FileNotFoundError):
        store.delete_file(Path("file.bin"))


def test_available_days_uses_model_query_and_returns_compressed_days(monkeypatch):
    class Model:
        available_days = Mock(return_value="statement")

    class Scalars:
        def all(self):
            return [date(2024, 1, 1), date(2024, 1, 3), date(2024, 1, 5)]

    session = Mock()
    session.scalars.return_value = Scalars()
    context = Mock()
    context.__enter__ = Mock(return_value=session)
    context.__exit__ = Mock(return_value=False)
    store = object.__new__(Store)
    store.session = Mock(return_value=context)
    monkeypatch.setitem(DB_MODELS, UnsupportedProduct, Model)

    result = store.available_days(
        cast(DataProduct, UnsupportedProduct),
        date(2024, 1, 1),
        date(2024, 1, 31),
        platform="platform",
    )

    assert list(result) == [date(2024, 1, 1), date(2024, 1, 3), date(2024, 1, 5)]
    Model.available_days.assert_called_once_with(
        date(2024, 1, 1),
        date(2024, 1, 31),
        platform="platform",
    )
    session.scalars.assert_called_once_with("statement")


def test_get_by_id_returns_product_and_reports_missing_rows():
    product = Mock()
    row = Mock()
    row.to_data_product.return_value = product
    session = Mock()
    session.scalars.return_value.one_or_none.return_value = row
    context = Mock()
    context.__enter__ = Mock(return_value=session)
    context.__exit__ = Mock(return_value=False)
    store = object.__new__(Store)
    store.session = Mock(return_value=context)

    assert store.get_by_id(SceneListProduct, 12) is product

    session.scalars.return_value.one_or_none.return_value = None
    with pytest.raises(LookupError, match="No SceneList found for ID 12"):
        store.get_by_id(SceneListProduct, 12)


def test_delete_removes_row_and_supports_error_ok(monkeypatch):
    class Model:
        __name__ = "Model"
        find = Mock(return_value="statement")

    product = UnsupportedProduct(versions=Versions({}))
    session = Mock()
    context = Mock()
    context.__enter__ = Mock(return_value=session)
    context.__exit__ = Mock(return_value=False)
    store = object.__new__(WritableStore)
    store.session = Mock()
    store.session.begin.return_value = context
    monkeypatch.setitem(DB_MODELS, UnsupportedProduct, Model)
    row = Mock()
    session.scalars.return_value.one_or_none.return_value = row

    store.delete(product)
    session.delete.assert_called_once_with(row)

    session.scalars.return_value.one_or_none.return_value = None
    store.delete(product, error_ok=True)
    with pytest.raises(LookupError, match="No Model found"):
        store.delete(product)


def test_ensure_version_commits_refreshes_and_loads_relationship():
    store = object.__new__(WritableStore)
    version_set = Mock()
    version_set.versions = []
    store._ensure_version = Mock(return_value=version_set)
    session = Mock()
    context = Mock()
    context.__enter__ = Mock(return_value=session)
    context.__exit__ = Mock(return_value=False)
    store.session = Mock(return_value=context)
    versions = Versions({VersionedComponent.SOFTWARE: "1.2.3"})

    assert store.ensure_version(versions) is version_set
    store._ensure_version.assert_called_once_with(session, versions)
    session.commit.assert_called_once_with()
    session.refresh.assert_called_once_with(version_set)


def test_ensure_version_reports_missing_components_and_version_sets(monkeypatch):
    store = object.__new__(WritableStore)
    session = Mock()
    session.scalars.return_value.all.return_value = []

    with pytest.raises(RuntimeError, match="all component versions"):
        store._ensure_version(
            session,
            Versions({VersionedComponent.SOFTWARE: "1.2.3"}),
        )

    monkeypatch.setattr(
        implementation_module.Versions,
        "current",
        Mock(return_value=Versions({})),
    )
    session.scalar.return_value = None
    with pytest.raises(RuntimeError, match="Failed to ensure version set"):
        store._ensure_version(session)
