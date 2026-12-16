import logging
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

import concord.products as products
import concord.storage.local.models as models
from concord.config import SystemConfig
from concord.products.base import DataProduct
from concord.storage import interface
from concord.storage.local.models.versions import version_set_versions
from concord.time import DayList
from concord.versions import Versions
from sqlalchemy import Select, and_, create_engine, func, or_, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

logger = logging.getLogger(__name__)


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
        try:
            self.engine = create_engine(self.config.storage.local.db_url)
            self.session = sessionmaker(self.engine)
            # TODO: Check migrations here.
        except Exception as e:
            logger.error(f'Error connecting to database: {e}')
            raise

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
        """Put a scene list into the store."""
        scene_list_product = cast(products.SceneList, data_product)
        with self.session.begin() as session:
            version_set = self._ensure_version(
                session,
                scene_list_product.versions,
            )
            scene_list = models.SceneList(
                platform=scene_list_product.platform,
                sensor=scene_list_product.sensor,
                region=scene_list_product.region,
                day=scene_list_product.day,
                scene_times=scene_list_product.scene_times,
                version_set=version_set,
            )
            session.add(scene_list)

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
        requested_versions = dict(version.root)

        version_count = (
            select(func.count(version_set_versions.c.version_id))
            .where(
                version_set_versions.c.version_set_id == models.VersionSet.id
            )
            .correlate(models.VersionSet)
            .scalar_subquery()
        )
        matches = [
            select(version_set_versions.c.version_id)
            .join(
                models.Version,
                models.Version.id == version_set_versions.c.version_id,
            )
            .where(
                version_set_versions.c.version_set_id == models.VersionSet.id,
                models.Version.component == component,
                models.Version.version == value,
            )
            .correlate(models.VersionSet)
            .exists()
            for component, value in requested_versions.items()
        ]
        statement = (
            select(models.VersionSet)
            .options(selectinload(models.VersionSet.versions))
            .where(version_count == len(requested_versions), *matches)
            .order_by(models.VersionSet.id)
            .limit(1)
        )
        version_set = session.scalar(statement)
        if version_set is not None:
            return version_set

        version_conditions = [
            and_(
                models.Version.component == component,
                models.Version.version == value,
            )
            for component, value in requested_versions.items()
        ]
        existing_versions = (
            session.scalars(
                select(models.Version).where(or_(*version_conditions))
            ).all()
            if version_conditions
            else []
        )
        version_models = {
            (existing.component, existing.version): existing
            for existing in existing_versions
        }
        for component, value in requested_versions.items():
            key = (component, value)
            if key not in version_models:
                version_models[key] = models.Version(
                    component=component,
                    version=value,
                )

        now = datetime.now(UTC)
        version_set = models.VersionSet(
            created_at=now,
            updated_at=now,
            versions=list(version_models.values()),
        )
        session.add(version_set)
        return version_set
