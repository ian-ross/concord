from __future__ import annotations

import subprocess
from enum import Enum
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from pydantic import RootModel

# We could use a semantic version type here, but we want to support different
# version formats (including SHA256 for Git commit hashes).
Version = str


class VersionedComponent(str, Enum):
    """Enum representing versioned components of the system."""
    SOFTWARE = 'software'
    GOES_DATA_PREPARATION = 'goes_data_preparation'
    GOES_ABI_DETECTION_MODEL = 'goes_abi_detection_model'
    VIIRS_DATA_PREPARATION = 'viirs_data_preparation'
    VIIRS_DETECTION_MODEL = 'viirs_detection_model'
    ATTRIBUTION_MODEL = 'attribution_model'
    BASE_COMPOSITE_NAMES = 'base_composite_names'


class Versions(RootModel[dict[VersionedComponent, Version]]):
    """Pydantic model representing versions of various components."""

    @classmethod
    def current(cls) -> Versions:
        """Return the current versions of the components."""
        # TODO: Fill this in — get actual model/algorithm versions.
        return cls({
            VersionedComponent.SOFTWARE: concord_version(),
            VersionedComponent.GOES_DATA_PREPARATION: '1.0.0',
            VersionedComponent.GOES_ABI_DETECTION_MODEL: 'mcast-2.1',
            VersionedComponent.VIIRS_DATA_PREPARATION: '1.0.0',
            VersionedComponent.VIIRS_DETECTION_MODEL: 'mcast-2.1',
            VersionedComponent.ATTRIBUTION_MODEL: '1.0.0',
            VersionedComponent.BASE_COMPOSITE_NAMES: 'ash,human',
        })

    def __getitem__(self, key: VersionedComponent) -> Version:
        return self.root[key]

    def __setitem__(self, key: VersionedComponent, value: Version) -> None:
        self.root[key] = value

    def items(self):
        return self.root.items()

    def to_dict(self):
        return dict(self.root)

    def components(self) -> list[tuple[VersionedComponent, Version]]:
        return sorted(
            self.to_dict().items(),
            key=lambda item: item[0].name,
        )


def concord_version() -> Version:
    """Get Concord software version.

    For installed versions, this returns the version from the package metadata.
    In development versions, it attempts to get the version from Git tags. If
    neither is available, it returns 'unknown'.
    """

    # For installed versions.
    try:
        return version('concord')
    except PackageNotFoundError:
        pass

    # For development versions.
    try:
        description = subprocess.check_output(
            ['git', 'describe', '--tags', '--match', 'v[0-9]*', '--always', '--dirty'],
            cwd=Path(__file__).parents[4],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'
    return description.removeprefix('v')
