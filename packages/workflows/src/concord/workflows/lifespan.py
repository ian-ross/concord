from pathlib import Path

from concord.config import SystemConfig
from concord.storage.interface import WritableStore
from pydantic import BaseModel, ConfigDict


class Lifespan(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    config_path: Path
    config: SystemConfig
    store: WritableStore
