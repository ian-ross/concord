import logging
from datetime import UTC, date, datetime
from pathlib import Path

from concord.config import SystemConfig
from concord.products.base import DataProduct
from concord.storage import interface
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.time import DayList
from concord.versions import Versions
from sqlalchemy import and_, create_engine, func, or_, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import selectinload, sessionmaker

logger = logging.getLogger(__name__)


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
        try:
            return URL.create(
                drivername='postgresql',
                username=self.db_user,
                password=self.db_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_database
            )
        except Exception as e:
            raise ValueError(f'Error creating database URL: {e}')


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
        # Implement logic to retrieve the data product from local storage
        pass

    def available_days(
            self,
            start: date,
            end: date,
            data_product: DataProduct,
            **kwargs
    ) -> DayList:
        # Implement logic to find available days for the data product in local storage
        pass

    def retrieve_file(self, path: Path) -> Path:
        return super().retrieve_file(path)


class WritableStore(interface.WritableStore, Store):
    def __init__(self, config: SystemConfig):
        super().__init__(config)

    def put(self, data_product: DataProduct, **kwargs) -> None:
        """Put a data product into the store."""
        ...

    def ensure_version(self, version: Versions | None = None) -> VersionSetModel:
        if version is None:
            version = Versions.current()
        requested_versions = dict(version.root)

        with self.session() as session:
            # Correlated SQL fragment, evaluated for each row in version_sets:
            #
            #   (SELECT count(vsv.version_id)
            #    FROM version_set_versions AS vsv
            #    WHERE vsv.version_set_id = version_sets.id)
            version_count = (
                select(func.count(version_set_versions.c.version_id))
                .where(
                    version_set_versions.c.version_set_id == VersionSetModel.id
                )
                .correlate(VersionSetModel)
                .scalar_subquery()
            )
            # One correlated EXISTS fragment is added for every requested
            # (component, version) pair:
            #
            #   EXISTS (
            #       SELECT vsv.version_id
            #       FROM version_set_versions AS vsv
            #       JOIN versions AS v ON v.id = vsv.version_id
            #       WHERE vsv.version_set_id = version_sets.id
            #         AND v.component = :component
            #         AND v.version = :version
            #   )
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
            # Together, the count and EXISTS fragments require an exact set match.
            # The count rejects sets with extra versions, while each EXISTS requires
            # one requested version. The primary SQL query is equivalent to:
            #
            #   SELECT vs.id, vs.created_at, vs.updated_at
            #   FROM version_sets AS vs
            #   WHERE (
            #       SELECT count(vsv.version_id)
            #       FROM version_set_versions AS vsv
            #       WHERE vsv.version_set_id = vs.id
            #   ) = :requested_version_count
            #     AND EXISTS (...)  -- repeated for each requested pair
            #   ORDER BY vs.id
            #   LIMIT 1
            #
            # selectinload() then fetches the versions for the matching set with:
            #
            #   SELECT vs.id, v.id, v.component, v.version
            #   FROM version_sets AS vs
            #   JOIN version_set_versions AS vsv ON vs.id = vsv.version_set_id
            #   JOIN versions AS v ON v.id = vsv.version_id
            #   WHERE vs.id IN (:version_set_id)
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
            # Fetch any Version rows that can be reused. For N requested pairs,
            # SQLAlchemy expands this to:
            #
            #   SELECT id, component, version
            #   FROM versions
            #   WHERE (component = :component_1 AND version = :version_1)
            #      OR (component = :component_2 AND version = :version_2)
            #      OR ...
            #
            # No query runs when the requested mapping is empty.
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
            # commit() flushes representative SQL like the following. The versions
            # INSERT runs only for requested pairs not found by the query above.
            #
            #   INSERT INTO versions (component, version)
            #   VALUES (:component, :version)
            #   RETURNING id
            #
            #   INSERT INTO version_sets (created_at, updated_at)
            #   VALUES (:created_at, :updated_at)
            #   RETURNING id
            #
            #   INSERT INTO version_set_versions (version_set_id, version_id)
            #   VALUES (:version_set_id, :version_id)
            session.commit()
            # refresh() reloads the committed VersionSet row:
            #
            #   SELECT id, created_at, updated_at
            #   FROM version_sets
            #   WHERE id = :version_set_id
            session.refresh(version_set)
            # Load the collection before the session closes so the returned model
            # can be inspected without another database query. The lazy load is:
            #
            #   SELECT v.id, v.component, v.version
            #   FROM versions AS v
            #   JOIN version_set_versions AS vsv ON v.id = vsv.version_id
            #   WHERE vsv.version_set_id = :version_set_id
            list(version_set.versions)
            return version_set
