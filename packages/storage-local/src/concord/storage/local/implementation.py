import logging
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

from concord.config import SystemConfig
from concord.products.base import DataProduct
from concord.products.scene_list import SceneList as SceneListProduct
from concord.storage import interface
from concord.storage.local.models import SceneList as SceneListModel
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.time import DayList
from concord.versions import Versions
from sqlalchemy import Select, and_, create_engine, func, or_, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, selectinload, sessionmaker

logger = logging.getLogger(__name__)


DB_MODELS: dict = {
    SceneListProduct: SceneListModel,
}


class Config:
    def __init__(self, config: SystemConfig):
        self.file_root = Path(config.get('storage.local.file-root'))
        self.db_user = config.get('storage.local.db-user', 'concord')
        self.db_password = config.get('storage.local.db-password')
        self.db_host = config.get('storage.local.db-host', 'localhost')
        self.db_port = int(config.get('storage.local.db-port', 5432))
        self.db_database = config.get('storage.local.db-database', 'concord')

    @property
    def db_url(self) -> URL:
        return URL.create(
            drivername='postgresql',
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_database
        )


class Store(interface.Store):
    """Local storage implementation of the Store interface."""

    def __init__(self, config: SystemConfig):
        self.config = Config(config)
        self.file_root = self.config.file_root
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
            self.engine = create_engine(self.config.db_url)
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
            return db_row.to_data_product()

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


class WritableStore(interface.WritableStore, Store):
    def __init__(self, config: SystemConfig):
        super().__init__(config)

    def put(self, data_product: DataProduct) -> None:
        """Put a scene list into the store."""
        scene_list_product = cast(SceneListProduct, data_product)
        with self.session.begin() as session:
            version_set = self._ensure_version(
                session,
                scene_list_product.versions,
            )
            scene_list = SceneListModel(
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

    def ensure_version(self, version: Versions | None = None) -> VersionSetModel:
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
    ) -> VersionSetModel:
        if version is None:
            version = Versions.current()
        requested_versions = dict(version.root)

        version_count = (
            select(func.count(version_set_versions.c.version_id))
            .where(
                version_set_versions.c.version_set_id == VersionSetModel.id
            )
            .correlate(VersionSetModel)
            .scalar_subquery()
        )
        matches = [
            select(version_set_versions.c.version_id)
            .join(
                VersionModel,
                VersionModel.id == version_set_versions.c.version_id,
            )
            .where(
                version_set_versions.c.version_set_id == VersionSetModel.id,
                VersionModel.component == component,
                VersionModel.version == value,
            )
            .correlate(VersionSetModel)
            .exists()
            for component, value in requested_versions.items()
        ]
        statement = (
            select(VersionSetModel)
            .options(selectinload(VersionSetModel.versions))
            .where(version_count == len(requested_versions), *matches)
            .order_by(VersionSetModel.id)
            .limit(1)
        )
        version_set = session.scalar(statement)
        if version_set is not None:
            return version_set

        version_conditions = [
            and_(
                VersionModel.component == component,
                VersionModel.version == value,
            )
            for component, value in requested_versions.items()
        ]
        existing_versions = (
            session.scalars(
                select(VersionModel).where(or_(*version_conditions))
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
                version_models[key] = VersionModel(
                    component=component,
                    version=value,
                )

        now = datetime.now(UTC)
        version_set = VersionSetModel(
            created_at=now,
            updated_at=now,
            versions=list(version_models.values()),
        )
        session.add(version_set)
        return version_set
