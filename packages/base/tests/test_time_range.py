import json
from datetime import datetime, timedelta

import pytest
from concord.time import utc_datetime
from concord.time_range import TimeList, TimeSequence
from pydantic import BaseModel, ValidationError


class TimeListModel(BaseModel):
    times: TimeList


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
