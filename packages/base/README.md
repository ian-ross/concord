# Concord base science package

## System configuration

`SystemConfig` is a Pydantic model whose nested models match the tables in
`local-config.toml`. TOML keys keep their hyphenated spelling through Pydantic
aliases, while Python code uses snake case attributes.

```python
from pathlib import Path

from concord.config import SystemConfig

config = SystemConfig.from_toml(Path("local-config.toml"))

assert config.tmp_dir == Path("/data/concord-scratch")
assert config.storage.api.api_url == "http://localhost:7777/api/v1"
assert config.storage.local.db_port == 5432
assert config.workflows.hatchet_db_host == "localhost"
```

A value beginning with `@` comes from an environment variable. A value
beginning with `@@` produces a literal leading `@`. Pydantic validates the
resolved values and rejects unknown keys.

Because `SystemConfig` inherits from `BaseModel`, another Pydantic model can
use it directly:

```python
from pydantic import BaseModel


class Lifespan(BaseModel):
    config: SystemConfig


lifespan = Lifespan(config=config)
```

## External services

The `concord.services` package provides clients for three external data
services.

## GMN camera archive

`concord.services.gmn.CameraArchive` lists, searches, and downloads contrail
camera data from the Global Meteor Network archive. It requires an archive
bearer token (which can be generated from the Nimbus web application once you
have login credentials there). The `RunDirectory` class helps to access
downloaded run products, including frame times, flight tracks, and contrail
detections.

## NASA LAADS

`concord.services.laads.LAADSClient` lists and downloads satellite data views
(granules) from the NASA LAADS archive. (This is primarily used for data from
the VIIRS instrument.) A LAADS bearer token is required when constructing the
client (you can get a token by registering for an account at
https://urs.earthdata.nasa.gov/). Granule searches accept a product name and
UTC time range.

## Space-Track

`concord.services.space_track.TLEDatabase` stores time-dependent two-line
elements (TLEs) expressing satellite orbital parameters in SQLite. It requires
login credentials to retrieve TLEs from the Space-Track servce, and `lookup()`
returns a `pyorbital.orbital.Orbital` for the nearest available TLE.
