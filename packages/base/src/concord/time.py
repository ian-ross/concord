from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Self

import pandas as pd
from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema


def utc_datetime(
        year: int, month: int, day: int,
        hour: int = 0, minute: int = 0, second: int = 0,
        microsecond: int = 0
) -> datetime:
    """Create a UTC datetime object."""
    return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=UTC)


def format_time(dt: datetime, suffix: str | None = None) -> str:
    s = dt.strftime('%Y%m%dT%H%M%SZ')
    if suffix is not None:
        s += f'.{suffix}'
    return s


def round_time(dt: datetime, rounding: str) -> datetime:
    return pd.Timestamp(dt).round(rounding).to_pydatetime()  # type: ignore


@dataclass
class TimeSequence:
    """A sequence of regularly spaced datetimes."""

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

    def __contains__(self, item: datetime) -> bool:
        if self.length == 0:
            return False
        if self.step is None:
            return item == self.start
        if item < self.start:
            return False
        delta = item - self.start
        return (
            delta.total_seconds() % self.step.total_seconds() == 0 and
            delta // self.step < self.length
        )


class TimeList:
    """A list of datetimes, compressed into sequences of regularly spaced times."""

    def __init__(self, times: Sequence[datetime] | None = None):
        self.sequences: list[TimeSequence] = []
        if times is None:
            return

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

    def __contains__(self, item: datetime) -> bool:
        for sequence in self.sequences:
            if item in sequence:
                return True
        return False

    def __getitem__(self, index: int) -> datetime:
        if index < 0:
            index += len(self)
        if index < 0 or index >= len(self):
            raise IndexError("index out of range")

        for sequence in self.sequences:
            if index < len(sequence):
                return list(sequence)[index]
            index -= len(sequence)

        raise IndexError("index out of range")

    def __add__(self, other: TimeList) -> TimeList:
        return TimeList.from_sequences(self.sequences + other.sequences)

    def nearest(self, dt: datetime) -> datetime | None:
        """Return the nearest datetime in the list to the given datetime."""
        if not self.sequences:
            return None

        nearest = None
        nearest_delta = timedelta.max

        for sequence in self.sequences:
            for t in sequence:
                delta = abs(t - dt)
                if nearest is None or delta < nearest_delta:
                    nearest = t
                    nearest_delta = delta

        return nearest


@dataclass
class DaySequence:
    """A sequence of regularly spaced dates."""

    start: date
    length: int = 1
    step: int | None = None

    def __post_init__(self):
        if self.length < 0:
            raise ValueError("length must be non-negative")
        if self.step is not None and self.step <= 0:
            raise ValueError("step must be positive")

    def __iter__(self):
        for i in range(self.length):
            yield self.start + timedelta(
                days=self.step * i if self.step is not None else 0
            )

    def __len__(self):
        return self.length


class DayList:
    """A list of dates, compressed into sequences of regularly spaced days."""

    def __init__(self, days: Sequence[date]):
        self.sequences: list[DaySequence] = []
        sorted_days = sorted(days)
        index = 0

        while index < len(sorted_days):
            if index + 2 < len(sorted_days):
                step = (sorted_days[index + 1] - sorted_days[index]).days
                next_step = (
                    sorted_days[index + 2] - sorted_days[index + 1]
                ).days

                if step == next_step and step > 0:
                    length = 3
                    while (
                        index + length < len(sorted_days)
                        and (
                            sorted_days[index + length]
                            - sorted_days[index + length - 1]
                        ).days
                        == step
                    ):
                        length += 1

                    self.sequences.append(
                        DaySequence(sorted_days[index], length, step)
                    )
                    index += length
                    continue

            self.sequences.append(DaySequence(sorted_days[index]))
            index += 1

    @classmethod
    def from_sequences(cls, sequences: list[DaySequence]) -> Self:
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
        sequences_schema = handler.generate_schema(list[DaySequence])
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
