from abc import ABC, abstractmethod
from datetime import date

from concord.products.base import DataProduct
from concord.time import DayList


class Store(ABC):
    @abstractmethod
    def get[T: DataProduct](self, data_product: type[T], **kwargs) -> T:
        """Get a data product from the store."""
        pass

    @abstractmethod
    def available_days(
            self,
            start: date,
            end: date,
            data_product: DataProduct,
            **kwargs
    ) -> DayList:
        """Get a list of days for which a data product is available."""
        pass


class WritableStore(Store):
    @abstractmethod
    def put(self, data_product: DataProduct, **kwargs) -> None:
        """Put a data product into the store."""
        ...
