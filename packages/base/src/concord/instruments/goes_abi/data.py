from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import chain
from pathlib import Path
from typing import cast

import s3fs
import xarray as xr
from concord.bands import BandArray
from concord.enums import Platform, Region
from concord.instruments.goes_abi.grid import ABIGrid
from concord.products.detections import DetectionMask, DetectionOutlines
from concord.products.scene_list import SceneList
from concord.time import TimeList
from pydantic import BaseModel


class PipelineInput(BaseModel):
    tmp_dir: Path
    platform: Platform
    scene_time: datetime
    conus_scene_times: SceneList
    full_disk_scene_times: SceneList


class PipelineOutput(BaseModel):
    """Output of the GOES ABI processing pipeline."""
    composites: dict[str, Path]
    detection_mask: DetectionMask
    detection_outlines: DetectionOutlines


def pipeline(input: PipelineInput) -> PipelineOutput:
    # 1. Identify the GOES ABI scenes to use for the given scene time.

    # 2. Download the necessary GOES ABI files from S3.

    # 3. Produce composites.

    # 4. Blend and reproject data.

    # 5. Run detection model.

    # 6. Create outlines.

    return PipelineOutput(
        composites={}
    )


def _s3_bucket(platform: Platform) -> str:
    match platform:
        case Platform.GOES_19:
            return 'noaa-goes19'
        case Platform.GOES_18:
            return 'noaa-goes18'
        case _:
            raise ValueError(f'Unsupported platform: {platform}')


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
        s3.glob(f'{rad_prefix}/{hr:02d}/{file_prefix}*') for hr in range(24)
    )
    scene_times = [_goes_scene_start_time(f) for f in files if f.endswith('.nc')]

    return TimeList(scene_times)


@dataclass
class GOESFiles:
    mcmipc: Path
    c11: Path
    c13: Path
    c14: Path
    c15: Path

    def to_dict(self) -> dict:
        return {
            'mcmipc': str(self.mcmipc),
            'c11': str(self.c11),
            'c13': str(self.c13),
            'c14': str(self.c14),
            'c15': str(self.c15)
        }

    @classmethod
    def from_dict(cls, d: dict) -> GOESFiles:
        return cls(
            mcmipc=Path(d['mcmipc']),
            c11=Path(d['c11']),
            c13=Path(d['c13']),
            c14=Path(d['c14']),
            c15=Path(d['c15'])
        )

    def __post_init__(self):
        for attr in ['mcmipc', 'c11', 'c13', 'c14', 'c15']:
            if isinstance(getattr(self, attr), str):
                setattr(self, attr, Path(getattr(self, attr)))

    def load_brightness_temperatures(self, data_dir: Path) -> BandArray:
        """Load radiance data from the GOES ABI MCMIPC file."""
        ds = xr.open_dataset(data_dir / self.mcmipc.name)
        data = BandArray(grid=ABIGrid(ds))
        data['C11'] = ds.CMI_C11.to_numpy()
        data['C13'] = ds.CMI_C13.to_numpy()
        data['C14'] = ds.CMI_C14.to_numpy()
        data['C15'] = ds.CMI_C15.to_numpy()
        return data


s3 = s3fs.S3FileSystem(anon=True)


def _goes_scene_start_time(fname: str) -> datetime:
    """Extract the start time from a GOES filename."""
    parts = fname.split('/')[-1].split('_')
    start = next(part for part in parts if part.startswith('s'))
    return datetime.strptime(start[1:14], '%Y%j%H%M%S').replace(tzinfo=UTC)


def _list_files(dt: date) -> dict[datetime, GOESFiles]:
    """List GOES data files for the given date.

    List files in s3://noaa-goes19/ABI-L1b-RadC/YYYY/DDD/HH for HH in 00, 01,
    ..., 23 and YYYY/DDD for the requested date.
    """
    yday = dt.toordinal() - date(dt.year, 1, 1).toordinal() + 1

    radc = {}
    radc_prefix = f'noaa-goes19/ABI-L1b-RadC/{dt.year}/{yday:03d}'
    for ch in ['C11', 'C13', 'C14', 'C15']:
        file_prefix = f'OR_ABI-L1b-RadC-M6{ch}'
        files = chain.from_iterable(
            cast(list[str], s3.glob(f'{radc_prefix}/{hr:02d}/{file_prefix}*'))
            for hr in range(24)
        )
        radc[ch] = {_goes_scene_start_time(f): f for f in files if f.endswith('.nc')}

    mcmipc_prefix = f'noaa-goes19/ABI-L2-MCMIPC/{dt.year}/{yday:03d}'
    mcmipc_files = chain.from_iterable(
        cast(list[str], s3.ls(f'{mcmipc_prefix}/{hr:02d}'))
        for hr in range(24)
    )
    mcmipc = {_goes_scene_start_time(f): f for f in mcmipc_files if f.endswith('.nc')}

    result = {}
    for d, path in mcmipc.items():
        if all(d in radc[ch] for ch in ['C11', 'C13', 'C14', 'C15']):
            result[d] = GOESFiles(
                mcmipc=Path(path),
                c11=Path(radc['C11'][d]),
                c13=Path(radc['C13'][d]),
                c14=Path(radc['C14'][d]),
                c15=Path(radc['C15'][d])
            )
    return result


def list_files(dt: date) -> dict[datetime, GOESFiles]:
    all_files_cache = Path('all_files_cache.json')
    if all_files_cache.exists():
        with open(all_files_cache) as fp:
            all_files = {
                datetime.fromisoformat(k): GOESFiles.from_dict(v)
                for k, v in json.load(fp).items()
            }
    else:
        all_files = _list_files(dt)
        with open(all_files_cache, 'w') as fp:
            json.dump(
                {k.isoformat(): v.to_dict() for k, v in all_files.items()},
                fp, indent=2
            )
    return all_files
