import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from concord.config import SystemConfig
from concord.dependencies import provide

from .gmn import CameraArchive
from .laads import LAADSClient
from .space_track import TLEDatabase


@contextmanager
def provide_services(config: SystemConfig) -> Iterator[None]:
    gmn = CameraArchive(config.services.gmn.token)
    laads = LAADSClient(config.services.laads.token)
    with tempfile.TemporaryDirectory(dir=config.tmp_dir) as tmp_dir:
        db_path = Path(tmp_dir) / 'tle.db'
        tle_db = TLEDatabase.from_config(db_path, config)
        with provide({
            CameraArchive: gmn,
            LAADSClient: laads,
            TLEDatabase: tle_db,
        }):
            yield
