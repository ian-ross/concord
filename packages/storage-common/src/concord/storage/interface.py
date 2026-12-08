from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path

from concord.products.base import DataProduct
from concord.time import DayList


class Store(ABC):
    @abstractmethod
    def get[T: DataProduct](self, data_product: type[T], **kwargs) -> T:
        """Get a data product from the store."""

    # TODO: The exact mechanism of how this works depends on the exact store
    # type. An API store will have to have a local cache directory, while a
    # local store can either copy files into a local cache, make symlinks in a
    # cache, or just return the original file path.
    @abstractmethod
    def retrieve_file(self, path: Path) -> Path:
        """Retrieve a file from the store and return its local path."""

    @abstractmethod
    def available_days(
            self,
            data_product: DataProduct,
            start: date | None = None,
            end: date | None = None,
            **kwargs
    ) -> DayList:
        """Get a list of days for which a data product is available."""


class WritableStore(ABC):
    @abstractmethod
    def put(self, data_product: DataProduct) -> None:
        """Put a data product into the store."""
        ...
