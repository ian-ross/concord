from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Self

from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema


def utc_datetime(
        year: int, month: int, day: int,
        hour: int = 0, minute: int = 0, second: int = 0,
        microsecond: int = 0
) -> datetime:
    """Create a UTC datetime object."""
    return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=UTC)


@dataclass
class TimeSequence:
    start: datetime
    length: int = 1
    step: timedelta | None = None

    def __post_init__(self):
        if self.length < 0:
            raise ValueError("length must be non-negative")
        if self.step is not None and self.step.total_seconds() <= 0:
            raise ValueError("step must be positive")

    def __iter__(self):
        for i in range(self.length):
            yield self.start + (self.step * i if self.step else timedelta(0))

    def __len__(self):
        return self.length


class TimeList:
    def __init__(self, times: list[datetime]):
        self.sequences: list[TimeSequence] = []
        sorted_times = sorted(times)
        index = 0

        while index < len(sorted_times):
            if index + 2 < len(sorted_times):
                step = sorted_times[index + 1] - sorted_times[index]
                next_step = sorted_times[index + 2] - sorted_times[index + 1]

                if step == next_step and step > timedelta(0):
                    length = 3
                    while (
                        index + length < len(sorted_times)
                        and sorted_times[index + length]
                        - sorted_times[index + length - 1]
                        == step
                    ):
                        length += 1

                    self.sequences.append(
                        TimeSequence(sorted_times[index], length, step)
                    )
                    index += length
                    continue

            self.sequences.append(TimeSequence(sorted_times[index]))
            index += 1

    @classmethod
    def from_sequences(cls, sequences: list[TimeSequence]) -> Self:
        result = cls.__new__(cls)
        result.sequences = list(sequences)
        return result

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        _source_type: Any,
        handler: GetCoreSchemaHandler,
    ) -> CoreSchema:
        _ = _source_type  # unused
        sequences_schema = handler.generate_schema(list[TimeSequence])
        from_sequences = core_schema.no_info_after_validator_function(
            cls.from_sequences,
            sequences_schema,
        )

        return core_schema.json_or_python_schema(
            json_schema=from_sequences,
            python_schema=core_schema.union_schema([
                core_schema.is_instance_schema(cls),
                from_sequences,
            ]),
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda value: value.sequences,
                return_schema=sequences_schema,
            ),
        )

    def __repr__(self) -> str:
        return f"{type(self).__name__}(sequences={self.sequences!r})"

    def __iter__(self):
        for sequence in self.sequences:
            yield from sequence

    def __len__(self):
        return sum(len(sequence) for sequence in self.sequences)
