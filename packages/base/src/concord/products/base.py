from abc import ABC, abstractmethod
from pathlib import Path

from concord.storage.interface import Store
from concord.versions import Versions
from pydantic import BaseModel, Field


class DataProduct(BaseModel):
    """Base class for all data products."""
    versions: Versions = Field(default_factory=Versions.current)

    def fill(self, store: Store) -> None:
        """Fill in any missing fields of the data product from the store."""
        ...


class FileBackedDataProduct(DataProduct, ABC):
    """Base class for data products that are backed by files."""

    @property
    @abstractmethod
    def path(self) -> Path:
        """Return the path to the data product."""

    def alt_path(self, file_type: str) -> Path | None:
        """Return an alternative path to the data product with a different file
        type."""
        return None
