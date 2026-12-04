from datetime import date, datetime

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement
from sqlalchemy.orm import DeclarativeBase, mapped_column
from typing_extensions import Annotated


class Base(DeclarativeBase):
    pass

intpk = Annotated[int, mapped_column(primary_key=True)]

datetimepk = Annotated[datetime, mapped_column(primary_key=True)]

datepk = Annotated[date, mapped_column(primary_key=True)]

polygon = Annotated[
    WKBElement,
    mapped_column(Geometry(geometry_type='POLYGON', dimension=2, srid=4326))
]
