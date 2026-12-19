import json
from datetime import date, timedelta
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.products import AreaInfo
from concord.storage.local.models.detection_mask import DetectionMask
from concord.storage.local.models.scene_list import SceneList
from concord.storage.local.models.types import AreaInfoJSON, TimeListJSON
from concord.time import TimeList, TimeSequence, utc_datetime
from sqlalchemy import Table, create_engine, select
from sqlalchemy.orm import Session


def test_scene_list_uses_registered_time_list_type():
    assert isinstance(SceneList.__table__.c.scene_times.type, TimeListJSON)


def test_detection_mask_uses_registered_area_info_type():
    assert isinstance(DetectionMask.__table__.c.area_info.type, AreaInfoJSON)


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
                id=1,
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


def test_area_info_json_round_trip():
    engine = create_engine("sqlite://")
    cast(Table, DetectionMask.__table__).create(engine)
    area_info = AreaInfo(
        area_id="test-area",
        description="Test area",
        proj_id="test-projection",
        projection='GEOGCRS["WGS 84"]',
        width=100,
        height=50,
        area_extent=(-120.0, 20.0, -60.0, 55.0),
    )

    with Session(engine) as session:
        session.add(
            DetectionMask(
                id=1,
                platform=Platform.GOES_19,
                sensor=Sensor.ABI,
                region=Region.CONCORD_CONUS,
                scene_time=utc_datetime(2024, 1, 1),
                area_info=area_info,
                version_set_id=1,
            )
        )
        session.commit()

        stored = session.scalars(select(DetectionMask)).one()
        assert stored.area_info == area_info

    with engine.connect() as connection:
        encoded = connection.exec_driver_sql(
            "SELECT area_info FROM detection_masks"
        ).scalar_one()

    assert json.loads(encoded) == {
        "area_id": "test-area",
        "description": "Test area",
        "proj_id": "test-projection",
        "projection": 'GEOGCRS["WGS 84"]',
        "width": 100,
        "height": 50,
        "area_extent": [-120.0, 20.0, -60.0, 55.0],
    }
