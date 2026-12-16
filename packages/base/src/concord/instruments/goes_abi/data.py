from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from itertools import chain
from typing import cast

import fsspec
import s3fs
from concord.enums import Platform, Region
from concord.time import TimeList
from satpy.readers.core.remote import FSFile
from satpy.scene import Scene

logger = logging.getLogger(__name__)


def list_scenes(platform: Platform, region: Region, day: date) -> TimeList:
    if platform != Platform.GOES_19:
        raise ValueError(f'Unsupported platform: {platform}')
    if region not in (Region.GOES_ABI_CONUS, Region.GOES_ABI_FULL_DISK):
        raise ValueError(f'Unsupported region: {region}')

    yday = day.toordinal() - date(day.year, 1, 1).toordinal() + 1

    var_name = 'RadC' if region == Region.GOES_ABI_CONUS else 'RadF'
    rad_prefix = f'{_s3_bucket(platform)}/ABI-L1b-{var_name}/{day.year}/{yday:03d}'
    file_prefix = f'OR_ABI-L1b-{var_name}-M6C11'
    files = chain.from_iterable(
        cast(list[str], s3.glob(f'{rad_prefix}/{hr:02d}/{file_prefix}*'))
        for hr in range(24)
    )
    scene_times = [_goes_scene_start_time(f) for f in files if f.endswith('.nc')]

    return TimeList(scene_times)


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


def load_goes_abi_scene(platform: Platform, region: Region, scene_time: datetime) -> Scene:
    var_name = _var_name(region)
    year = scene_time.year
    yday = scene_time.timetuple().tm_yday
    hour = scene_time.hour
    file_glob = (
        f'{_s3_bucket(platform)}/{var_name}/'
        f'{year}/{yday:03d}/{hour:02d}/'
        f'OR_{var_name}-*_s{scene_time:%Y%j%H%M%S}{scene_time.microsecond // 100_000}_*.nc'
    )
    logger.info(f'Loading GOES ABI scene from S3: {file_glob}')
    files = [FSFile(f) for f in fsspec.open_files(
        'simplecache::s3://' + file_glob, s3={'anon': True}
    )]
    logger.info(f'Found {len(files)} files for scene time {scene_time.isoformat()}')
    return Scene(
        files,
        reader='abi_l1b',
        # This argument is necessary to avoid Dask warnings later: there are
        # sometimes some very small negative radiances in the GOES ABI L1b
        # files, which can cause problems when computing brightness
        # temperatures.
        reader_kwargs={'clip_negative_radiances': True}
    )


s3 = s3fs.S3FileSystem(anon=True)


def _goes_scene_start_time(fname: str) -> datetime:
    """Extract the start time from a GOES filename."""
    parts = fname.split('/')[-1].split('_')
    start = next(part for part in parts if part.startswith('s'))
    return datetime.strptime(start[1:15], '%Y%j%H%M%S%f').replace(tzinfo=UTC)
