from __future__ import annotations

import logging
from datetime import datetime
from importlib.resources import files
from pathlib import Path

from concord.composites import composite_dependencies
from concord.enums import Platform, Region, Sensor
from concord.grid import LCC_GRID
from concord.instruments import Detector
from concord.products.composite import Composite
from concord.products.detections import DetectionMask, DetectionOutlines
from concord.time import TimeList
from concord.versions import VersionedComponent, Versions
from pydantic import BaseModel

from .blend import blend_scenes
from .data import load_goes_abi_scene

logger = logging.getLogger(__name__)

DETECTION_MODEL_DIR = files('concord.assets') / 'models' / 'goes-abi-detection'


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


def pipeline(
        input: PipelineInput,
        versions: Versions | None = None
) -> PipelineOutput:
    if versions is None:
        versions = Versions.current()

    # Identify the GOES ABI scenes to use for the given scene time.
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

    # Load detection model.
    model_dir = (
        DETECTION_MODEL_DIR /
        versions[VersionedComponent.GOES_ABI_DETECTION_MODEL]
    )
    logger.info('Loading detection model from %s', model_dir)
    detector = Detector.load(model_dir)

    # Set up Satpy scenes to pull the necessary GOES ABI files from S3.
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

    # Blend full disk and CONUS data, including channels needed for all
    # composites and the detection model.
    channels = (
        composite_dependencies(Sensor.ABI, 'ash') |
        composite_dependencies(Sensor.ABI, 'human') |
        detector.channels
    )
    logger.info('Blending channels: %s', ', '.join(channels))
    blended_scene = blend_scenes(full_disk_scene, conus_scene, channels)

    # Produce composites.
    composites = {}
    for composite_name in ('ash', 'human'):
        composite = Composite(
            platform=input.platform,
            sensor=Sensor.ABI,
            scene_time=conus_scene_time,
            composite_name=composite_name
        )
        composite_path = composite.write_geotiff(blended_scene, input.tmp_dir)
        composites[composite_name] = (composite, composite_path)

    # Reproject blended data to working LCC grid.
    # TODO: Think about the extent of this grid. Should it be the same as the
    # CONUS extent, or should it be the full disk extent?
    logger.info('Resampling data to LCC grid')
    lcc_scene = blended_scene.resample(LCC_GRID.area, resampler='bilinear')

    # 6. Run detection model.
    logger.info('Detecting contrails')
    detection_mask = DetectionMask.from_mask(
        platform=input.platform,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        scene_time=conus_scene_time,
        mask=detector(lcc_scene)
    )

    # 7. Create outlines.
    # outlines = mask_to_outlines(detection_mask.mask, lcc_scene)
    # TODO: Create outlines from detection mask.

    return PipelineOutput(
        composites=composites,
        detection_mask=detection_mask,
        detection_outlines=DetectionOutlines(
            platform=input.platform,
            sensor=Sensor.ABI,
            region=Region.GOES_ABI_CONUS,
            scene_time=conus_scene_time,
            # TODO: Fill in.
            outlines=[]
        )
    )
