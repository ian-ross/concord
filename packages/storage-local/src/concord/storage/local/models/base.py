from abc import ABC
from datetime import date, datetime
from typing import Annotated, ClassVar

from concord.products import AreaInfo
from concord.time import TimeList
from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement
from sqlalchemy import BIGINT, TIMESTAMP
from sqlalchemy.orm import DeclarativeBaseNoMeta, mapped_column

from .types import AreaInfoJSON, TimeListJSON


class Base(DeclarativeBaseNoMeta, ABC):
    type_annotation_map: ClassVar = {
        int: BIGINT,
        datetime: TIMESTAMP(timezone=True),
        TimeList: TimeListJSON(),
        AreaInfo: AreaInfoJSON(),
    }


intpk = Annotated[int, mapped_column(primary_key=True)]

datetimepk = Annotated[datetime, mapped_column(primary_key=True)]

datepk = Annotated[date, mapped_column(primary_key=True)]

polygon = Annotated[
    WKBElement, mapped_column(Geometry(geometry_type="POLYGON", dimension=2, srid=4326))
]
