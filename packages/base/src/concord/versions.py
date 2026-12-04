from __future__ import annotations

from pydantic import BaseModel

# We could use a semantic version type here, but we want to support different
# version formats (including SHA256 for Git commit hashes).
Version = str


class Versions(BaseModel):
    """Pydantic model representing versions of various components."""
    software: Version
    goes_data_preparation: Version
    goes_abi_detection_model: Version
    viirs_data_preparation: Version
    viirs_detection_model: Version
    attribution_model: Version

    @classmethod
    def current(cls) -> Versions:
        """Return the current versions of the components."""
        # TODO: Fill this in — get the actual versions from the software, models, etc.
        return cls(
            software='1.0.0',
            goes_data_preparation='1.0.0',
            goes_abi_detection_model='1.0.0',
            viirs_data_preparation='1.0.0',
            viirs_detection_model='1.0.0',
            attribution_model='1.0.0',
        )
