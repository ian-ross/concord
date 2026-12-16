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
    def retrieve_file(self, store_path: Path, local_path: Path) -> None:
        """Retrieve a file from the store to a selected local path."""

    @abstractmethod
    def available_days(
            self,
            data_product: DataProduct,
            start: date | None = None,
            end: date | None = None,
            **kwargs
    ) -> DayList:
        """Get a list of days for which a data product is available."""


class WritableStore(Store, ABC):
    @abstractmethod
    def put(self, data_product: DataProduct) -> None:
        """Put a data product into the store."""

    @abstractmethod
    def save_file(self, local_path: Path, store_path: Path) -> None:
        """Save a local file to the store at a particular store path."""

    @abstractmethod
    def delete(self, data_product: DataProduct, error_ok: bool = False) -> None:
        """Delete a data product from the store."""

    @abstractmethod
    def delete_file(self, store_path: Path, error_ok: bool = False) -> None:
        """Delete a file from the store at a particular store path."""
