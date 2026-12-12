import logging
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.instruments.goes_abi import PipelineInput, PipelineOutput, pipeline
from concord.products import SceneList
from hatchet_sdk import Context, Hatchet
from pydantic import BaseModel

from .lifespan import Lifespan

logger = logging.getLogger(__name__)
hatchet = Hatchet()


class GOESDayProcessingInput(BaseModel):
    platform: Platform
    day: date


class GOESSceneProcessingInput(BaseModel):
    platform: Platform
    day: date
    scene_time: datetime


class GOESProcessingOutput(BaseModel):
    success: bool


@hatchet.task(name='process_goes_scene', input_validator=GOESSceneProcessingInput)
async def process_goes_scene(
        task_input: GOESSceneProcessingInput,
        ctx: Context
) -> GOESProcessingOutput:
    store = cast(Lifespan, ctx.lifespan).store
    system_config = cast(Lifespan, ctx.lifespan).config

    # Get system root temporary directory.
    tmp_dir = system_config.tmp_dir

    # Get full list of scenes for the given day for CONUS and full disk data.
    # Both are needed because we blend the CONUS data with the nearest full
    # disk scene to make a "best effort" data set. We use the full disk data
    # from the day before and after to ensure we have the nearest full disk
    # scene available for blending.
    conus_times = SceneList.for_day(
        task_input.platform, Sensor.ABI, Region.GOES_ABI_CONUS, task_input.day
    ).scene_times
    full_disk_times = (
        SceneList.for_day(
            task_input.platform, Sensor.ABI, Region.GOES_ABI_FULL_DISK,
            task_input.day - timedelta(days=1),
        ).scene_times +
        SceneList.for_day(
            task_input.platform, Sensor.ABI, Region.GOES_ABI_FULL_DISK,
            task_input.day,
        ).scene_times +
        SceneList.for_day(
            task_input.platform, Sensor.ABI, Region.GOES_ABI_FULL_DISK,
            task_input.day + timedelta(days=1),
        ).scene_times
    )

    with tempfile.TemporaryDirectory(dir=tmp_dir) as scene_tmp_dir:
        pipeline_input = PipelineInput(
            tmp_dir=Path(scene_tmp_dir),
            platform=task_input.platform,
            scene_time=task_input.scene_time,
            conus_scene_times=conus_times,
            full_disk_scene_times=full_disk_times
        )

        # Run full GOES ABI processing pipeline for the given scene.
        pipeline_output = pipeline(pipeline_input)

        try:
            # Save composite cloud optimized GeoTIFF files to the store.
            _save_composites(pipeline_output, task_input, store)

            # Save contrail detection mask file to the store.
            # _save_contrail_detections(pipeline_output, task_input, store)

            # Save contrail outlines to the store database.
            # _save_contrail_outlines(pipeline_output, task_input, store)

            # Save GOES scene row to the store database.
            # _save_goes_scene_row(pipeline_output, task_input, store)
        except Exception as e:
            # On error, clean up any partial output that may have been saved to
            # the store to avoid orphaned files.
            logger.error(f'Error saving GOES scene processing output: {e}')
            # _purge_partial_output(pipeline_output, task_input, store)
            return GOESProcessingOutput(success=False)

    return GOESProcessingOutput(success=True)


def _save_composites(
        pipeline_output: PipelineOutput,
        task_input: GOESSceneProcessingInput,
        store
) -> None:
    for composite_name, composite_path in pipeline_output.composites.items():
        store_path = (
            Path('composites') /
            composite_name /
            task_input.platform.path_value /
            'goes-abi' /
            task_input.day.isoformat() /
            composite_path.name
        )
        store.save_file(local_path=composite_path, store_path=store_path)


@hatchet.durable_task(name='process_goes_day', input_validator=GOESDayProcessingInput)
async def process_goes_day(
        task_input: GOESDayProcessingInput,
        ctx: Context
) -> None:
    conus_scene_list = SceneList.for_day(
        task_input.platform, Sensor.ABI, Region.GOES_ABI_CONUS, task_input.day
    )
    scene_children = [
        process_goes_scene.create_bulk_run_item(
            input=GOESSceneProcessingInput(
                platform=task_input.platform,
                day=task_input.day,
                scene_time=scene_time
            )
        )
        for scene_time in conus_scene_list.scene_times
    ]
    await process_goes_scene.aio_run_many(scene_children)


