import os
from collections.abc import AsyncGenerator
from pathlib import Path

from concord.config import SystemConfig
from concord.storage.interface import Store
from concord.workflows import (
    Lifespan,
    build_scene_list,
    process_goes_day,
    process_goes_scene,
)
from hatchet_sdk import Hatchet


async def lifespan() -> AsyncGenerator[Lifespan, None]:
    config_path_str = os.environ.get('CONCORD_CONFIG')
    if config_path_str is None:
        raise RuntimeError("CONCORD_CONFIG environment variable is not set.")
    store_type = os.environ.get('CONCORD_STORE_TYPE')
    if store_type is None:
        raise RuntimeError("CONCORD_STORE_TYPE environment variable is not set.")

    config_path = Path(config_path_str)
    config = SystemConfig.from_toml(config_path)
    os.environ['TMPDIR'] = str(config.tmp_dir)
    store: Store | None = None
    match store_type:
        case 'local':
            from concord.storage.local import WritableStore as LocalStore
            store = LocalStore(config)
        # case 'api':
        #     from concord.storage.api import WritableStore as APIStore
        #     store = APIStore(config)
        case _:
            raise RuntimeError(f"Unknown store type: {store_type}")

    yield Lifespan(
        config_path=config_path,
        config=config,
        store=store
    )


hatchet = Hatchet()


worker = hatchet.worker(
    name='concord-worker',
    slots=1,
    workflows=[
        build_scene_list,
        process_goes_day,
        process_goes_scene
    ],
    lifespan=lifespan
)

def main() -> None:
    worker.start()


if __name__ == "__main__":
    main()
