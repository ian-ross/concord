# TODO: Figure out better task timeouts.

import logging
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.instruments.goes_abi import PipelineInput, PipelineOutput, pipeline
from concord.products import SceneList
from concord.storage.interface import WritableStore
from concord.time import TimeList
from concord.versions import Versions
from hatchet_sdk import Context
from pydantic import BaseModel

from .client import hatchet
from .lifespan import Lifespan

logger = logging.getLogger(__name__)


class GOESDayProcessingInput(BaseModel):
    platform: Platform
    day: date
    versions: Versions | None = None


class GOESSceneProcessingInput(BaseModel):
    platform: Platform
    day: date
    scene_time: datetime
    versions: Versions | None = None


class GOESProcessingOutput(BaseModel):
    success: bool


@hatchet.task(
    name='process_goes_scene',
    input_validator=GOESSceneProcessingInput,
    execution_timeout=timedelta(minutes=15),
    schedule_timeout=timedelta(hours=3)
)
def process_goes_scene(
        task_input: GOESSceneProcessingInput,
        ctx: Context
) -> GOESProcessingOutput:
    """"Process a single GOES ABI scene for the given platform and scene time.

    Prerequisites:
        - The store must contain a SceneList for the given platform and sensor
          ABI for:
          * The CONUS region for the given day.
          * The full disk region for the given day, as well as the day before
            and after.
    """

    store = cast(Lifespan, ctx.lifespan).store
    system_config = cast(Lifespan, ctx.lifespan).config

    # Get system root temporary directory.
    tmp_dir = system_config.tmp_dir

    # Get full list of scenes for the given day for CONUS and full disk data.
    # Both are needed because we blend the CONUS data with the nearest full
    # disk scene to make a "best effort" data set. We use the full disk data
    # from the day before and after to ensure we have the nearest full disk
    # scene available for blending.
    conus_times = store.get(
        SceneList,
        platform=task_input.platform,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        day=task_input.day
    ).scene_times
    full_disk_times = TimeList()
    for delta in [-1, 0, 1]:
        full_disk_times += store.get(
            SceneList,
            platform=task_input.platform,
            sensor=Sensor.ABI,
            region=Region.GOES_ABI_FULL_DISK,
            day=task_input.day + timedelta(days=delta)
        ).scene_times

    with tempfile.TemporaryDirectory(dir=tmp_dir) as scene_tmp_dir:
        pipeline_input = PipelineInput(
            tmp_dir=Path(scene_tmp_dir),
            platform=task_input.platform,
            scene_time=task_input.scene_time,
            conus_scene_times=conus_times,
            full_disk_scene_times=full_disk_times
        )

        # Run full GOES ABI processing pipeline for the given scene and save
        # results to store.
        pipeline_output = pipeline(pipeline_input, task_input.versions)
        try:
            _save_composites(pipeline_output, store)
            _save_contrail_detections(pipeline_output, Path(scene_tmp_dir), store)
            _save_contrail_outlines(pipeline_output, store)
        except Exception as e:
            # On error, clean up any partial output that may have been saved to
            # the store to avoid orphaned files.
            logger.error(f'Error saving GOES scene processing output: {e}')
            _purge_partial_output(pipeline_output, store)
            return GOESProcessingOutput(success=False)

    return GOESProcessingOutput(success=True)


def _purge_partial_output(
        pipeline_output: PipelineOutput,
        store: WritableStore
) -> None:
    # Delete any composite files that were saved to the store.
    for composite, _ in pipeline_output.composites.values():
        store.delete_file(composite.path, error_ok=True)
        store.delete(composite, error_ok=True)

    # Delete detection mask file from the store.
    store.delete_file(pipeline_output.detection_mask.path, error_ok=True)
    store.delete(pipeline_output.detection_mask, error_ok=True)

    # Delete detection outlines from the store database.
    store.delete(pipeline_output.detection_outlines, error_ok=True)


def _save_composites(pipeline_output: PipelineOutput, store: WritableStore) -> None:
    for composite, composite_path in pipeline_output.composites.values():
        store.put(composite)
        store.save_file(local_path=composite_path, store_path=composite.path)


def _save_contrail_detections(
        pipeline_output: PipelineOutput,
        tmp_dir: Path,
        store: WritableStore
) -> None:
    detection_mask = pipeline_output.detection_mask
    detection_mask.to_dataframe().to_parquet(
        tmp_dir / 'detection_mask.parquet', index=False
    )
    store.put(detection_mask)
    store.save_file(
        local_path=tmp_dir / 'detection_mask.parquet',
        store_path=detection_mask.path
    )


def _save_contrail_outlines(
        pipeline_output: PipelineOutput,
        store: WritableStore
) -> None:
    store.put(pipeline_output.detection_outlines)


@hatchet.durable_task(
    name='process_goes_day',
    input_validator=GOESDayProcessingInput,
    execution_timeout=timedelta(hours=24),
    schedule_timeout=timedelta(hours=3)
)
async def process_goes_day(
        task_input: GOESDayProcessingInput,
        ctx: Context
) -> None:
    """"Process GOES ABI scenes for a whole day for the given platform.

    Prerequisites:
        - The store must contain a SceneList for the given platform and sensor
          ABI for:
          * The CONUS region for the given day (used here and in scene
            processing workflow).
          * The full disk region for the given day, as well as the day before
            and after (used only in scene processing workflow).

    """
    store = cast(Lifespan, ctx.lifespan).store
    conus_scene_list = store.get(
        SceneList,
        platform=task_input.platform,
        sensor=Sensor.ABI,
        region=Region.GOES_ABI_CONUS,
        day=task_input.day
    )
    scene_children = [
        process_goes_scene.create_bulk_run_item(
            input=GOESSceneProcessingInput(
                platform=task_input.platform,
                day=task_input.day,
                scene_time=scene_time,
                versions=task_input.versions
            )
        )
        for scene_time in conus_scene_list.scene_times
    ]
    await process_goes_scene.aio_run_many(
        scene_children, wait_for_result=False
    )
