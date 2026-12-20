from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from concord.dependencies import inject, injected
from concord.enums import Platform, Region
from concord.instruments.transits import TransitFinder
from concord.services import LAADSClient
from concord.time import utc_datetime, TimeList

# TODO: Make this configurable.
MAX_WORKERS = 8

logger = logging.getLogger(__name__)


@dataclass
class VIIRSProducts:
    """VIIRS product names for a given platform."""
    image_data: str
    image_navigation: str
    moderate_data: str
    moderate_navigation: str

PRODUCTS = {
    Platform.NOAA_20: VIIRSProducts(
        image_data='VJ102IMG',
        image_navigation='VJ103IMG',
        moderate_data='VJ102MOD',
        moderate_navigation='VJ103MOD'
    ),
    Platform.NOAA_21: VIIRSProducts(
        image_data='VJ202IMG',
        image_navigation='VJ203IMG',
        moderate_data='VJ202MOD',
        moderate_navigation='VJ203MOD'
    ),
    Platform.SUOMI_NPP: VIIRSProducts(
        image_data='VNP02IMG',
        image_navigation='VNP03IMG',
        moderate_data='VNP02MOD',
        moderate_navigation='VNP03MOD'
    )
}

# Platform IDs.
PLATFORMS = list(PRODUCTS.keys())


@inject
def list_scenes(
        platform: Platform,
        region: Region,
        day: date,
        channels: set[str],
        transit_finder: TransitFinder = injected(),
        laads: LAADSClient = injected()
) -> TimeList:
    """List the VIIRS scenes available for the given platform, region, and
    day. Include only scenes that have all of the specified channels available.
    """
    if platform not in PRODUCTS:
        raise ValueError(f'Unsupported platform: {platform}')
    if region != Region.CONCORD_CONUS:
        raise ValueError(f'Unsupported region: {region}')

    # M (moderate) or I (image) for each channel type, e.g. M14, I01, etc.
    bands = set(ch[0] for ch in channels)

    # Full day.
    start_time = utc_datetime(day.year, day.month, day.day)
    end_time = start_time + timedelta(days=1)

    def get(product, transit):
        return laads.list_granules(
            product,
            start=transit.enter.time, end=transit.leave.time
        )

    futs = []
    prods = PRODUCTS[platform]

    data_times = set()
    nav_times = set()

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for t in transit_finder(platform, start_time, end_time, region.extent):
            if 'M' in bands:
                futs.append(ex.submit(get, prods.moderate_data, t))
                futs.append(ex.submit(get, prods.moderate_navigation, t))
            if 'I' in bands:
                futs.append(ex.submit(get, prods.image_data, t))
                futs.append(ex.submit(get, prods.image_navigation, t))
        for f in as_completed(futs):
            granules = f.result()
            if not granules:
                continue
            if (
                    granules[0].startswith(prods.image_data) or
                    granules[0].startswith(prods.moderate_data)
            ):
                data_times |= set(_viirs_scene_time(g) for g in granules)
            else:
                nav_times |= set(_viirs_scene_time(g) for g in granules)

        if data_times != nav_times:
            logger.warning(
                'Mismatched data and navigation granules for %s: %s vs %s',
                platform, data_times, nav_times
            )

    return TimeList(sorted(data_times))


def _viirs_scene_time(fname: str) -> datetime:
    # File names are like: VNP02MOD.A2024001.1718.002.2024006101151.nc
    time_parts = '.'.join(fname.split('.')[1:3])
    return datetime.strptime(time_parts, 'A%Y%j.%H%M').replace(tzinfo=UTC)
