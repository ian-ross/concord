from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
import tempfile

from concord.composites import composite_dependencies
from concord.enums import Platform, Region, Sensor
from concord.products.composite import Composite
from concord.products.detections import DetectionMask, DetectionOutlines
from concord.time import TimeList
from pydantic import BaseModel
from rasterio.shutil import copy
from satpy.scene import Scene

from .blend import blend_scenes
from .data import load_goes_abi_scene

logger = logging.getLogger(__name__)


class PipelineInput(BaseModel):
    tmp_dir: Path
    platform: Platform
    scene_time: datetime
    conus_scene_times: TimeList
    full_disk_scene_times: TimeList


class PipelineOutput(BaseModel):
    """Output of the GOES ABI processing pipeline."""
    composites: dict[str, tuple[Composite, Path]]
    detection_mask: DetectionMask
    detection_outlines: DetectionOutlines


def pipeline(input: PipelineInput) -> PipelineOutput:
    # 1. Identify the GOES ABI scenes to use for the given scene time.
    if input.scene_time not in input.conus_scene_times:
        raise ValueError(f'No CONUS scene found for {input.scene_time}')
    conus_scene_time = input.scene_time
    full_disk_scene_time = input.full_disk_scene_times.nearest(conus_scene_time)
    if full_disk_scene_time is None:
        raise ValueError(f'No full disk scene near to {conus_scene_time}')
    logger.info(
        'Using CONUS scene %s and full disk scene %s',
        conus_scene_time.isoformat(), full_disk_scene_time.isoformat()
    )

    # 2. Set up Satpy scenes to pull the necessary GOES ABI files from S3.
    conus_scene = load_goes_abi_scene(
        platform=input.platform,
        region=Region.GOES_ABI_CONUS,
        scene_time=conus_scene_time
    )
    full_disk_scene = load_goes_abi_scene(
        platform=input.platform,
        region=Region.GOES_ABI_FULL_DISK,
        scene_time=full_disk_scene_time
    )

    # 3. Blend full disk and CONUS data.
    # TODO: Add channels for detection model.
    channels = (
        composite_dependencies(Sensor.ABI, 'ash') |
        composite_dependencies(Sensor.ABI, 'human')
    )
    logger.info('Blending channels: %s', ', '.join(channels))
    blended_scene = blend_scenes(full_disk_scene, conus_scene, channels)

    # 4. Produce composites.
    composites = {
        c: make_composite(
            blended_scene, input.platform, input.scene_time, c, input.tmp_dir
        )
        for c in ('ash', 'human')
    }

    # 5. Reproject blended data.
    # TODO: Reproject to LCC grid for detection model.
    # lcc_scene = blended_scene.resample(
    #     'lcc'
    # )

    # 6. Run detection model.
    # TODO: Run detection model on reprojected data.

    # 7. Create outlines.
    # TODO: Create outlines from detection mask.

    return PipelineOutput(
        composites=composites,
        detection_mask=DetectionMask(
            platform=input.platform,
            sensor=Sensor.ABI,
            region=Region.GOES_ABI_CONUS,
            scene_time=conus_scene_time,
            # TODO: Fill in.
            mask=[]
        ),
        detection_outlines=DetectionOutlines(
            platform=input.platform,
            sensor=Sensor.ABI,
            region=Region.GOES_ABI_CONUS,
            scene_time=conus_scene_time,
            # TODO: Fill in.
            outlines=[]
        )
    )


def make_composite(
        scene: Scene,
        platform: Platform,
        scene_time: datetime,
        composite_name: str,
        tmp_dir: Path
) -> tuple[Composite, Path]:
    composite = Composite(
        platform=platform,
        sensor=Sensor.ABI,
        scene_time=scene_time,
        composite_name=composite_name
    )
    with tempfile.TemporaryDirectory(dir=tmp_dir) as tmp_composite_dir:
        tmp_composite_path = Path(tmp_composite_dir) / f'{composite_name}.tif'
        scene.load([composite_name])
        logger.info('Saving temporary %s composite', composite_name)
        scene.save_dataset(
            composite_name,
            str(tmp_composite_path.resolve()),
            writer='geotiff',
            compress='deflate'
        )
        out_path = tmp_dir / f'{composite_name}.tif'
        logger.info('Saving %s COG composite to %s', composite_name, out_path)
        copy(
            str(tmp_composite_path.resolve()),
            str(out_path.resolve()),
            driver="COG",
            COMPRESS="ZSTD",
            BLOCKSIZE=512,
        )
    return composite, out_path
