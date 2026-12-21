from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from functools import reduce
from itertools import chain
import operator
from pathlib import Path
from typing import cast

from s3fs import S3FileSystem
from concord.dependencies import inject, injected
from concord.enums import Platform, Region
from concord.time import TimeList
from satpy.scene import Scene

logger = logging.getLogger(__name__)


@inject
def list_scenes(
        platform: Platform,
        region: Region,
        day: date,
        channels: set[str],
        s3: S3FileSystem = injected()
) -> TimeList:
    """List the GOES ABI scenes available for the given platform, region, and
    day. Include only scenes that have all of the specified channels available.
    """
    if platform != Platform.GOES_19:
        raise ValueError(f'Unsupported platform: {platform}')
    if region not in (Region.GOES_ABI_CONUS, Region.GOES_ABI_FULL_DISK):
        raise ValueError(f'Unsupported region: {region}')

    yday = day.toordinal() - date(day.year, 1, 1).toordinal() + 1
    var_name = 'RadC' if region == Region.GOES_ABI_CONUS else 'RadF'
    rad_prefix = f'{_s3_bucket(platform)}/ABI-L1b-{var_name}/{day.year}/{yday:03d}'
    scene_times: list[set[datetime]] = []
    for ch in channels:
        file_prefix = f'OR_ABI-L1b-{var_name}-M6{ch}'
        files = chain.from_iterable(
            cast(list[str], s3.glob(f'{rad_prefix}/{hr:02d}/{file_prefix}*'))
            for hr in range(24)
        )
        scene_times.append(set(
            _goes_scene_start_time(f) for f in files if f.endswith('.nc')
        ))

    return TimeList(list(reduce(operator.and_, scene_times)))


def _s3_bucket(platform: Platform) -> str:
    match platform:
        case Platform.GOES_19:
            return 'noaa-goes19'
        case Platform.GOES_18:
            return 'noaa-goes18'
        case _:
            raise ValueError(f'Unsupported platform: {platform}')


def _var_name(region: Region) -> str:
    match region:
        case Region.GOES_ABI_CONUS:
            return 'ABI-L1b-RadC'
        case Region.GOES_ABI_FULL_DISK:
            return 'ABI-L1b-RadF'
        case _:
            raise ValueError(f'Unsupported region: {region}')


def load_goes_abi_scene(
        platform: Platform,
        region: Region,
        scene_time: datetime,
        channels: set[str],
        tmp_dir: Path
) -> Scene:
    var_name = _var_name(region)
    year = scene_time.year
    yday = scene_time.timetuple().tm_yday
    hour = scene_time.hour
    filenames = [
        f'simplecache::s3://{_s3_bucket(platform)}/{var_name}/'
        f'{year}/{yday:03d}/{hour:02d}/'
        f'OR_{var_name}-M6{ch}_*_'
        f's{scene_time:%Y%j%H%M%S}{scene_time.microsecond // 100_000}_*.nc'
        for ch in channels
    ]
    logger.info(f'Loading GOES ABI scene from S3: s{scene_time:%Y%j%H%M%S}{scene_time.microsecond // 100_000}')
    return Scene(
        reader='abi_l1b',
        filenames=filenames,
        # This argument is necessary to avoid Dask warnings later: there are
        # sometimes some very small negative radiances in the GOES ABI L1b
        # files, which can cause problems when computing brightness
        # temperatures.
        reader_kwargs={
            'clip_negative_radiances': True,
            'storage_options': {
                's3': {'anon': True},
                'simplecache': {'cache_storage': str(tmp_dir / 'satpy-cache')}
            }
        }
    )


def _goes_scene_start_time(fname: str) -> datetime:
    """Extract the start time from a GOES filename."""
    parts = fname.split('/')[-1].split('_')
    start = next(part for part in parts if part.startswith('s'))
    return datetime.strptime(start[1:15], '%Y%j%H%M%S%f').replace(tzinfo=UTC)
