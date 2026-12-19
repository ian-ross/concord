from unittest.mock import Mock

import pytest
from concord.enums import Sensor
from concord.instruments import utils
from concord.versions import VersionedComponent, Versions


def model_versions() -> Versions:
    return Versions({
        VersionedComponent.GOES_ABI_DETECTION_MODEL: "goes-model",
        VersionedComponent.VIIRS_DETECTION_MODEL: "viirs-model",
        VersionedComponent.BASE_COMPOSITE_NAMES: "ash,human",
    })


@pytest.mark.parametrize(
    ("sensor", "model_name"),
    [(Sensor.ABI, "goes-model"), (Sensor.VIIRS, "viirs-model")],
)
def test_load_detector_selects_the_sensor_model(sensor, model_name, monkeypatch):
    load = Mock(return_value=Mock(name="detector"))
    monkeypatch.setattr(utils.Detector, "load", load)

    result = utils.load_detector(sensor, model_versions())

    assert result is load.return_value
    load.assert_called_once_with(utils.DETECTION_MODEL_DIR / model_name)


def test_load_detector_rejects_unsupported_sensor():
    with pytest.raises(ValueError, match="Unsupported sensor"):
        utils.load_detector(Sensor.CAMERA, model_versions())


def test_required_channels_unions_composites_and_detector_channels(monkeypatch):
    detector = Mock(channels={"C13", "C15"})
    load = Mock(return_value=detector)
    dependencies = Mock(side_effect=[{"C07", "C13"}, {"C14", "C16"}])
    monkeypatch.setattr(utils, "load_detector", load)
    monkeypatch.setattr(utils, "composite_dependencies", dependencies)
    versions = model_versions()

    result = utils.required_channels(Sensor.ABI, versions)

    assert result == {"C07", "C13", "C14", "C15", "C16"}
    load.assert_called_once_with(Sensor.ABI, versions)
    assert dependencies.call_args_list[0].args == (Sensor.ABI, "ash")
    assert dependencies.call_args_list[1].args == (Sensor.ABI, "human")
