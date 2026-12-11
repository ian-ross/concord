from pathlib import Path

from concord.config import SystemConfig
from concord.storage.interface import WritableStore
from pydantic import BaseModel


class Lifespan(BaseModel):
    config_path: Path
    config: SystemConfig
    store: WritableStore
