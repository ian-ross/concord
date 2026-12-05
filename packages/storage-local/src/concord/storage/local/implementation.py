import logging
from datetime import date
from pathlib import Path

from concord.config import SystemConfig
from concord.products.base import DataProduct
from concord.storage import interface
from concord.time import DayList
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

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


class WritableStore(interface.WritableStore):
    def put(self, data_product: DataProduct, **kwargs) -> None:
        """Put a data product into the store."""
        ...
