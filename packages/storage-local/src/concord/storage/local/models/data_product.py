from __future__ import annotations

from abc import abstractmethod
from datetime import UTC, datetime
from typing import Any

from concord import products
from sqlalchemy import Select
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base
from .versions import VersionMixin, VersionSet


class DataProduct[D: products.DataProduct](VersionMixin, Base):
    __abstract__ = True

    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(UTC)
    )

    @abstractmethod
    def to_data_product(self) -> D:
        """Convert this database row to a data product."""
        ...

    @classmethod
    @abstractmethod
    def from_data_product(cls, data_product: D, versions: VersionSet) -> DataProduct[D]:
        """Create a database row from the given data product."""
        ...

    @classmethod
    @abstractmethod
    def find(cls, data_product: D) -> Select[Any]:
        """Find the database row corresponding to the given data product."""
        ...
