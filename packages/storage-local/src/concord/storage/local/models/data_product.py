from abc import abstractmethod
from typing import Any

import concord.products as products
from sqlalchemy import Select

from .base import Base
from .versions import VersionMixin


class DataProduct[D: products.DataProduct](VersionMixin, Base):
    @abstractmethod
    def to_data_product(self) -> D:
        """Convert this database row to a data product."""
        ...

    @classmethod
    @abstractmethod
    def find(cls, data_product: D) -> Select[Any]:
        """Find the database row corresponding to the given data product."""
        ...
