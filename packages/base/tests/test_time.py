import json
from datetime import date, datetime, timedelta

import pytest
from concord.time import (
    DayList,
    DaySequence,
    TimeList,
    TimeSequence,
    round_time,
    format_time,
    utc_datetime,
)
from pydantic import BaseModel, ValidationError


class TimeListModel(BaseModel):
    times: TimeList


class DayListModel(BaseModel):
    days: DayList


def test_tstr_formats_utc_timestamp():
    value = utc_datetime(2026, 4, 5, 6, 7, 8)

    assert format_time(value) == "20260405T060708Z"


def test_round_time_uses_pandas_frequency_rules():
    value = utc_datetime(2026, 4, 5, 6, 7, 31)

    assert round_time(value, "min") == utc_datetime(2026, 4, 5, 6, 8)


def test_day_sequence_iterates_by_integer_day_step():
    sequence = DaySequence(date(2024, 1, 1), length=3, step=2)

    assert len(sequence) == 3
    assert list(sequence) == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
    ]


@pytest.mark.parametrize(
    "sequence",
    [
        DaySequence(date(2024, 1, 1), length=0),
        DaySequence(date(2024, 1, 1), length=1),
    ],
)
def test_day_sequence_accepts_non_negative_lengths(sequence):
    assert len(sequence) >= 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"length": -1},
        {"step": 0},
        {"step": -1},
    ],
)
def test_day_sequence_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        DaySequence(date(2024, 1, 1), **kwargs)


def test_day_list_compresses_and_sorts_days():
    day_list = DayList([
        date(2024, 1, 10),
        date(2024, 1, 5),
        date(2024, 1, 1),
        date(2024, 1, 3),
    ])

    assert day_list.sequences == [
        DaySequence(date(2024, 1, 1), length=3, step=2),
        DaySequence(date(2024, 1, 10)),
    ]
    assert len(day_list) == 4
    assert list(day_list) == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
        date(2024, 1, 10),
    ]


def test_day_list_repr_displays_compressed_sequences():
    day_list = DayList([
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
        date(2024, 1, 10),
    ])

    assert repr(day_list) == (
        "DayList(sequences=["
        "DaySequence(start=datetime.date(2024, 1, 1), length=3, step=2), "
        "DaySequence(start=datetime.date(2024, 1, 10), length=1, step=None)])"
    )


def test_day_list_pydantic_accepts_existing_instance():
    day_list = DayList([date(2024, 1, 1)])

    model = DayListModel(days=day_list)

    assert model.days is day_list


def test_day_list_pydantic_serializes_sequences():
    day_list = DayList([
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
        date(2024, 1, 10),
    ])
    model = DayListModel(days=day_list)

    assert model.model_dump() == {
        "days": [
            {
                "start": date(2024, 1, 1),
                "length": 3,
                "step": 2,
            },
            {
                "start": date(2024, 1, 10),
                "length": 1,
                "step": None,
            },
        ]
    }
    assert json.loads(model.model_dump_json()) == {
        "days": [
            {
                "start": "2024-01-01",
                "length": 3,
                "step": 2,
            },
            {
                "start": "2024-01-10",
                "length": 1,
                "step": None,
            },
        ]
    }


def test_day_list_pydantic_deserializes_sequences_without_recompression():
    model = DayListModel.model_validate({
        "days": [
            {"start": "2024-01-01", "length": 3, "step": 2},
            {"start": "2024-01-07", "length": 2, "step": 2},
        ]
    })

    assert model.days.sequences == [
        DaySequence(date(2024, 1, 1), length=3, step=2),
        DaySequence(date(2024, 1, 7), length=2, step=2),
    ]
    assert list(model.days) == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
        date(2024, 1, 7),
        date(2024, 1, 9),
    ]


def test_day_list_pydantic_json_schema_uses_day_sequences():
    schema = DayListModel.model_json_schema()

    assert schema["properties"]["days"]["type"] == "array"
    assert schema["properties"]["days"]["items"] == {
        "$ref": "#/$defs/DaySequence"
    }
    assert schema["$defs"]["DaySequence"]["properties"]["start"]["format"] == (
        "date"
    )
    assert schema["$defs"]["DaySequence"]["properties"]["step"]["anyOf"][0] == {
        "type": "integer",
    }


@pytest.mark.parametrize(
    "sequence",
    [
        {"start": "2024-01-01", "length": -1},
        {"start": "2024-01-01", "step": 0},
    ],
)
def test_day_list_pydantic_rejects_invalid_sequences(sequence):
    with pytest.raises(ValidationError):
        DayListModel.model_validate({"days": [sequence]})


def test_time_list_isolated_times():
    times = [
        "2024-01-01T00:00:00",
        "2024-01-01T00:05:00",
        "2024-01-01T00:12:00",
        "2024-01-01T00:25:00",
        "2024-01-01T00:54:00",
    ]
    time_list = TimeList([datetime.fromisoformat(t) for t in times])
    assert len(time_list.sequences) == 5
    assert len(time_list) == 5
    assert list(time_list) == [datetime.fromisoformat(t) for t in times]


def test_time_list_consecutive_times():
    times = [
        "2024-01-01T00:00:00",
        "2024-01-01T00:05:00",
        "2024-01-01T00:10:00",
        "2024-01-01T00:15:00",
        "2024-01-01T00:20:00",
    ]
    time_list = TimeList([datetime.fromisoformat(t) for t in times])
    assert len(time_list.sequences) == 1
    assert len(time_list) == 5
    assert list(time_list) == [datetime.fromisoformat(t) for t in times]


def test_time_list_mixed_times():
    times = [
        "2024-01-01T00:00:00",
        "2024-01-01T00:05:00",
        "2024-01-01T00:10:00",
        "2024-01-01T00:25:00",
        "2024-01-01T00:30:00",
        "2024-01-01T00:35:00",
    ]
    time_list = TimeList([datetime.fromisoformat(t) for t in times])
    assert len(time_list.sequences) == 2
    assert len(time_list) == 6
    assert list(time_list) == [datetime.fromisoformat(t) for t in times]


def test_time_list_repr_displays_compressed_sequences():
    time_list = TimeList([
        utc_datetime(2024, 1, 1, 0, 0),
        utc_datetime(2024, 1, 1, 0, 5),
        utc_datetime(2024, 1, 1, 0, 10),
        utc_datetime(2024, 1, 1, 0, 22),
    ])

    assert repr(time_list) == (
        "TimeList(sequences=["
        "TimeSequence(start=datetime.datetime(2024, 1, 1, 0, 0, tzinfo=datetime.timezone.utc), length=3, "
        "step=datetime.timedelta(seconds=300)), "
        "TimeSequence(start=datetime.datetime(2024, 1, 1, 0, 22, tzinfo=datetime.timezone.utc), length=1, "
        "step=None)])"
    )


def test_time_list_pydantic_accepts_existing_instance():
    time_list = TimeList([utc_datetime(2024, 1, 1)])

    model = TimeListModel(times=time_list)

    assert model.times is time_list


def test_time_list_pydantic_serializes_sequences():
    start = utc_datetime(2024, 1, 1)
    time_list = TimeList([
        start,
        start + timedelta(minutes=5),
        start + timedelta(minutes=10),
        start + timedelta(minutes=22),
    ])
    model = TimeListModel(times=time_list)

    assert model.model_dump() == {
        "times": [
            {
                "start": start,
                "length": 3,
                "step": timedelta(minutes=5),
            },
            {
                "start": start + timedelta(minutes=22),
                "length": 1,
                "step": None,
            },
        ]
    }
    assert json.loads(model.model_dump_json()) == {
        "times": [
            {
                "start": "2024-01-01T00:00:00Z",
                "length": 3,
                "step": "PT5M",
            },
            {
                "start": "2024-01-01T00:22:00Z",
                "length": 1,
                "step": None,
            },
        ]
    }


def test_time_list_pydantic_deserializes_sequences_without_recompression():
    model = TimeListModel.model_validate({
        "times": [
            {
                "start": "2024-01-01T00:00:00Z",
                "length": 3,
                "step": "PT5M",
            },
            {
                "start": "2024-01-01T00:15:00Z",
                "length": 3,
                "step": "PT5M",
            },
        ]
    })

    assert model.times.sequences == [
        TimeSequence(utc_datetime(2024, 1, 1), 3, timedelta(minutes=5)),
        TimeSequence(utc_datetime(2024, 1, 1, 0, 15), 3, timedelta(minutes=5)),
    ]
    assert list(model.times) == [
        utc_datetime(2024, 1, 1, 0, 0),
        utc_datetime(2024, 1, 1, 0, 5),
        utc_datetime(2024, 1, 1, 0, 10),
        utc_datetime(2024, 1, 1, 0, 15),
        utc_datetime(2024, 1, 1, 0, 20),
        utc_datetime(2024, 1, 1, 0, 25),
    ]


def test_time_list_pydantic_json_round_trip():
    original = TimeListModel(times=TimeList([
        utc_datetime(2024, 1, 1, 0, 0),
        utc_datetime(2024, 1, 1, 0, 5),
        utc_datetime(2024, 1, 1, 0, 10),
        utc_datetime(2024, 1, 1, 0, 22),
    ]))

    restored = TimeListModel.model_validate_json(original.model_dump_json())

    assert restored.times.sequences == original.times.sequences


def test_time_list_pydantic_json_schema_uses_time_sequences():
    schema = TimeListModel.model_json_schema()

    assert schema["properties"]["times"]["type"] == "array"
    assert schema["properties"]["times"]["items"] == {
        "$ref": "#/$defs/TimeSequence"
    }
    assert schema["$defs"]["TimeSequence"]["properties"]["start"]["format"] == (
        "date-time"
    )
    assert schema["$defs"]["TimeSequence"]["properties"]["step"]["anyOf"][0] == {
        "format": "duration",
        "type": "string",
    }


@pytest.mark.parametrize(
    "sequence",
    [
        {"start": "2024-01-01T00:00:00", "length": -1},
        {"start": "2024-01-01T00:00:00", "step": "PT0S"},
    ],
)
def test_time_list_pydantic_rejects_invalid_sequences(sequence):
    with pytest.raises(ValidationError):
        TimeListModel.model_validate({"times": [sequence]})


def test_time_sequence_membership_covers_empty_singleton_and_regular_sequences():
    start = utc_datetime(2024, 1, 1)
    empty = TimeSequence(start, length=0)
    singleton = TimeSequence(start)
    regular = TimeSequence(start, length=3, step=timedelta(minutes=5))

    assert start not in empty
    assert start in singleton
    assert start + timedelta(seconds=1) not in singleton
    assert start - timedelta(minutes=5) not in regular
    assert start + timedelta(minutes=10) in regular
    assert start + timedelta(minutes=7) not in regular
    assert start + timedelta(minutes=15) not in regular


def test_time_list_indexing_addition_membership_and_nearest():
    start = utc_datetime(2024, 1, 1)
    first = TimeList([
        start,
        start + timedelta(minutes=5),
        start + timedelta(minutes=10),
    ])
    second = TimeList([start + timedelta(minutes=30)])
    combined = first + second

    assert start + timedelta(minutes=5) in first
    assert start + timedelta(minutes=6) not in first
    assert first[0] == start
    assert first[-1] == start + timedelta(minutes=10)
    assert combined[3] == start + timedelta(minutes=30)
    assert combined.nearest(start + timedelta(minutes=8)) == (
        start + timedelta(minutes=10)
    )
    assert TimeList().nearest(start) is None
    with pytest.raises(IndexError, match="index out of range"):
        _ = first[3]
    with pytest.raises(IndexError, match="index out of range"):
        _ = first[-4]


def test_day_list_extends_a_regular_sequence_past_three_days():
    days = DayList([date(2024, 1, day) for day in (1, 3, 5, 7)])

    assert days.sequences == [
        DaySequence(date(2024, 1, 1), length=4, step=2)
    ]
