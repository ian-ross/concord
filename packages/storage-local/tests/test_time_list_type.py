import json
from datetime import date, timedelta
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.storage.local.models.scene_list import SceneList
from concord.storage.local.models.types import TimeListJSON
from concord.time import TimeList, TimeSequence, utc_datetime
from sqlalchemy import Table, create_engine, select
from sqlalchemy.orm import Session


def test_scene_list_uses_registered_time_list_type():
    assert isinstance(SceneList.__table__.c.scene_times.type, TimeListJSON)


def test_time_list_json_round_trip():
    engine = create_engine("sqlite://")
    cast(Table, SceneList.__table__).create(engine)

    start = utc_datetime(2024, 1, 1)
    scene_times = TimeList(
        [
            start,
            start + timedelta(minutes=5),
            start + timedelta(minutes=10),
            start + timedelta(minutes=22),
        ]
    )

    with Session(engine) as session:
        session.add(
            SceneList(
                platform=Platform.GOES_19,
                sensor=Sensor.ABI,
                region=Region.CONCORD_CONUS,
                day=date(2024, 1, 1),
                scene_times=scene_times,
                version_set_id=1,
            )
        )
        session.commit()

        stored = session.scalars(select(SceneList)).one()
        assert stored.scene_times.sequences == [
            TimeSequence(start, 3, timedelta(minutes=5)),
            TimeSequence(start + timedelta(minutes=22)),
        ]

    with engine.connect() as connection:
        encoded = connection.exec_driver_sql(
            "SELECT scene_times FROM scene_lists"
        ).scalar_one()

    assert json.loads(encoded) == [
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
