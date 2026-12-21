import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from s3fs import S3FileSystem
from concord.config import SystemConfig
from concord.dependencies import provide


@contextmanager
def provide_services(config: SystemConfig) -> Iterator[None]:
    from concord.instruments import TransitFinder
    from .gmn import CameraArchive
    from .laads import LAADSClient
    from .space_track import TLEDatabase

    gmn = CameraArchive(config.services.gmn.token)
    laads = LAADSClient(config.services.laads.token)
    s3 = S3FileSystem(anon=True)
    with tempfile.TemporaryDirectory(dir=config.tmp_dir) as tmp_dir:
        db_path = Path(tmp_dir) / 'tle.db'
        tle_db = TLEDatabase.from_config(db_path, config)
        transit_finder = TransitFinder(tle_db)
        with provide({
            CameraArchive: gmn,
            LAADSClient: laads,
            S3FileSystem: s3,
            TLEDatabase: tle_db,
            TransitFinder: transit_finder
        }):
            yield
