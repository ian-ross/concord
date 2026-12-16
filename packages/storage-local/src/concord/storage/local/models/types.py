from typing import Any

from concord.products import AreaInfo
from concord.time import TimeList
from pydantic import TypeAdapter
from sqlalchemy import JSON
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class TimeListJSON(TypeDecorator[TimeList]):
    """Store a TimeList in a JSON column."""

    impl = JSON
    cache_ok = True

    _adapter = TypeAdapter(TimeList)

    def process_bind_param(
        self,
        value: TimeList | None,
        dialect: Dialect,
    ) -> Any:
        _ = dialect
        if value is None:
            return None

        value = self._adapter.validate_python(value)
        return self._adapter.dump_python(value, mode="json")

    def process_result_value(
        self,
        value: Any,
        dialect: Dialect,
    ) -> TimeList | None:
        _ = dialect
        if value is None:
            return None

        return self._adapter.validate_python(value)


class AreaInfoJSON(TypeDecorator[AreaInfo]):
    """Store AreaInfo in a JSON column."""

    impl = JSON
    cache_ok = True

    def process_bind_param(
        self,
        value: AreaInfo | None,
        dialect: Dialect,
    ) -> Any:
        _ = dialect
        if value is None:
            return None

        value = AreaInfo.model_validate(value)
        return value.model_dump(mode="json")

    def process_result_value(
        self,
        value: Any,
        dialect: Dialect,
    ) -> AreaInfo | None:
        _ = dialect
        if value is None:
            return None

        return AreaInfo.model_validate(value)
