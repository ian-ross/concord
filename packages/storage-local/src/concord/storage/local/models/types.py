from typing import Any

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
