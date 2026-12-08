from concord.versions import Versions
from pydantic import BaseModel, Field


class DataProduct(BaseModel):
    """Base class for all data products."""
    versions: Versions = Field(default_factory=Versions.current)
