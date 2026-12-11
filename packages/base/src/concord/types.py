from typing import Annotated, Any, TypeVar

from pydantic import (
    AfterValidator,
    BeforeValidator,
    InstanceOf,
    PlainSerializer,
    WithJsonSchema,
)
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

T = TypeVar('T', bound=BaseGeometry)


def parse_geometry(value: Any) -> Any:
    if isinstance(value, dict):
        return shape(value)
    return value


def validate_geometry[T: BaseGeometry](value: T) -> T:
    if not value.is_valid:
        raise ValueError('Invalid geometry')
    return value


GeoJSON = Annotated[
    InstanceOf[T],
    BeforeValidator(parse_geometry),
    AfterValidator(validate_geometry),
    PlainSerializer(mapping, return_type=dict, when_used='json'),
    WithJsonSchema({'type': 'object'}),
]
