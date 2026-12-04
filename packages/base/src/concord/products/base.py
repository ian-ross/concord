from concord.versions import Versions
from pydantic import BaseModel


class DataProduct(BaseModel):
    """Base class for all data products."""
    versions: Versions = Versions.current()
