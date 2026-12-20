import logging
import shutil
from datetime import date
from pathlib import Path
from typing import cast

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from concord import products
from concord.config import SystemConfig
from concord.products.base import DataProduct
from concord.storage import interface
from concord.storage.local import models
from concord.time import DayList
from concord.versions import Versions
from sqlalchemy import Connection, Select, create_engine, select, tuple_
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.orm import Session, selectinload, sessionmaker

logger = logging.getLogger(__name__)

MIGRATIONS_PATH = Path(__file__).parent / 'alembic'


DB_MODELS: dict = {
    products.SceneList: models.SceneList,
    products.Composite: models.Composite,
    products.DetectionMask: models.DetectionMask,
    products.DetectionOutlines: models.DetectionOutlines,
}


class Store(interface.Store):
    """Local storage implementation of the Store interface."""

    def __init__(self, config: SystemConfig):
        self.config = config
        self.file_root = config.storage.local.file_root
        self._ensure_file_root()
        self._ensure_db()

    def _ensure_file_root(self):
        if self.file_root.exists() and not self.file_root.is_dir():
            raise ValueError(f'file_root {self.file_root} exists and is not a directory')
        if not self.file_root.exists():
            logger.info(f'Creating file_root directory {self.file_root}')
            self.file_root.mkdir(parents=True, exist_ok=True)

    def _ensure_db(self):
        engine = None
        try:
            engine = create_engine(
                self.config.storage.local.db_url,
                pool_pre_ping=True,
            )
            with engine.connect() as connection:
                connection.exec_driver_sql('SELECT 1')
                self._ensure_db_migrations(connection)
            session = sessionmaker(engine)
        except Exception:
            if engine is not None:
                engine.dispose()
            logger.exception('Failed to initialize local storage database')
            raise

        self.engine = engine
        self.session = session

    def _ensure_db_migrations(self, connection: Connection) -> None:
        migration_context = MigrationContext.configure(connection)
        database_heads = set(migration_context.get_current_heads())
        application_heads = set(ScriptDirectory(MIGRATIONS_PATH).get_heads())
        if database_heads != application_heads:
            database_revisions = ', '.join(sorted(database_heads)) or '<none>'
            application_revisions = ', '.join(sorted(application_heads)) or '<none>'
            raise RuntimeError(
                'Database migrations are not up to date '
                f'(database: {database_revisions}; '
                f'application: {application_revisions}). '
                'Run `just db-migrate` before starting the application.'
            )

    def get[T: DataProduct](self, data_product: type[T], **kwargs) -> T:
        """Get a data product from local storage."""

        db_model = DB_MODELS.get(data_product)
        if db_model is None:
            raise TypeError(f'Unsupported data product: {data_product!r}')
        statement = db_model.get(**kwargs)

        with self.session() as session:
            db_row = session.scalars(statement).one_or_none()
            if db_row is None:
                raise LookupError(f'No {db_model.__name__} found for {kwargs}')
            result = db_row.to_data_product()
            result.fill(self)
            return result

    def available_days(
            self,
            data_product: DataProduct,
            start: date | None = None,
            end: date | None = None,
            **kwargs
    ) -> DayList:
        db_model = DB_MODELS.get(data_product)
        if db_model is None:
            raise TypeError(f'Unsupported data product: {data_product!r}')
        statement = cast(Select[date], db_model.available_days(start, end, **kwargs))
        with self.session() as session:
            days = session.scalars(statement).all()
            return DayList(days)

    def retrieve_file(self, store_path: Path, local_path: Path) -> None:
        store_path = self.file_root / store_path
        if not store_path.exists():
            raise FileNotFoundError(f'Store path {store_path} does not exist')
        local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(store_path, local_path)

    def get_by_id[T: DataProduct](self, data_product: type[T], id: int) -> T:
        """Get a data product from local storage."""

        db_model = DB_MODELS.get(data_product)
        if db_model is None:
            raise TypeError(f'Unsupported data product: {data_product!r}')
        statement = (
            select(db_model).
            where(db_model.id == id).
            options(selectinload(db_model.version_set).
                    selectinload(models.VersionSet.versions))
        )
        with self.session() as session:
            db_row = session.scalars(statement).one_or_none()
            if db_row is None:
                raise LookupError(f'No {db_model.__name__} found for ID {id}')
            return db_row.to_data_product()


class WritableStore(interface.WritableStore, Store):
    def __init__(self, config: SystemConfig):
        super().__init__(config)

    def put(self, data_product: DataProduct) -> None:
        """Put a data product into the store."""
        db_model = DB_MODELS.get(type(data_product))
        if db_model is None:
            raise TypeError(f'Unsupported data product: {data_product!r}')
        with self.session.begin() as session:
            version_set = self._ensure_version(session, data_product.versions)
            db_row = db_model.from_data_product(data_product, version_set)
            session.add(db_row)

    def save_file(self, local_path: Path, store_path: Path) -> None:
        """Save a local file to the store at a particular store path."""
        if not local_path.exists():
            raise FileNotFoundError(f'Local path {local_path} does not exist')
        abs_store_path = self.file_root / store_path
        abs_store_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local_path, abs_store_path)

    def delete_file(self, store_path: Path, error_ok: bool = False) -> None:
        """Delete a file from the store at a particular store path."""
        abs_store_path = self.file_root / store_path
        try:
            abs_store_path.unlink()
        except FileNotFoundError:
            if not error_ok:
                raise

    def delete(self, data_product: DataProduct, error_ok: bool = False) -> None:
        """Delete a data product from the store."""
        db_model = DB_MODELS.get(type(data_product))
        if db_model is None:
            raise TypeError(f'Unsupported data product: {type(data_product)!r}')
        with self.session.begin() as session:
            statement = db_model.find(data_product)
            db_row = session.scalars(statement).one_or_none()
            if db_row is None:
                if not error_ok:
                    raise LookupError(f'No {db_model.__name__} found for model {data_product}')
                return
            session.delete(db_row)

    def ensure_version(self, version: Versions | None = None) -> models.VersionSet:
        with self.session() as session:
            version_set = self._ensure_version(session, version)
            session.commit()
            session.refresh(version_set)
            list(version_set.versions)
            return version_set

    def _ensure_version(
            self,
            session: Session,
            version: Versions | None = None,
    ) -> models.VersionSet:
        if version is None:
            version = Versions.current()

        requested_items = version.components()
        if requested_items:
            session.execute(
                postgresql_insert(models.Version)
                .values([
                    {'component': component, 'version': value}
                    for component, value in requested_items
                ])
                .on_conflict_do_nothing(
                    index_elements=[
                        models.Version.component,
                        models.Version.version,
                    ]
                )
            )
            version_models = session.scalars(
                select(models.Version).where(
                    tuple_(
                        models.Version.component,
                        models.Version.version,
                    ).in_(requested_items)
                )
            ).all()
        else:
            version_models = []

        version_models_by_key = {
            (item.component, item.version): item
            for item in version_models
        }
        if len(version_models_by_key) != len(requested_items):
            raise RuntimeError('Failed to ensure all component versions')

        contents_key = models.VersionSet.calc_contents_key(version)
        session.execute(
            postgresql_insert(models.VersionSet)
            .values(contents_key=contents_key)
            .on_conflict_do_nothing(
                index_elements=[models.VersionSet.contents_key]
            )
        )
        version_set = session.scalar(
            select(models.VersionSet)
            .options(selectinload(models.VersionSet.versions))
            .where(models.VersionSet.contents_key == contents_key)
        )
        if version_set is None:
            raise RuntimeError('Failed to ensure version set')

        version_set.versions = [
            version_models_by_key[item]
            for item in requested_items
        ]
        return version_set
