from importlib.metadata import PackageNotFoundError
from unittest.mock import Mock

from concord import versions as versions_module
from concord.versions import VersionedComponent, Versions, concord_version


def test_versions_mapping_helpers_and_current(monkeypatch):
    monkeypatch.setattr(versions_module, 'concord_version', lambda: '9.8.7')

    versions = Versions.current()
    versions[VersionedComponent.SOFTWARE] = '1.2.3'

    assert versions[VersionedComponent.SOFTWARE] == '1.2.3'
    assert dict(versions.items())[VersionedComponent.GOES_ABI_DETECTION_MODEL] == (
        'mcast-2.1'
    )
    assert versions.to_dict() is not versions.root
    assert versions.components() == sorted(
        versions.items(),
        key=lambda item: item[0].name,
    )


def test_concord_version_uses_package_metadata(monkeypatch):
    monkeypatch.setattr(versions_module, 'version', lambda package: '2.3.4')

    assert concord_version() == '2.3.4'


def test_concord_version_uses_git_and_handles_failure(monkeypatch):
    def missing_package(package):
        raise PackageNotFoundError(package)

    monkeypatch.setattr(versions_module, 'version', missing_package)
    check_output = Mock(return_value='v1.2.3-4-gabcdef-dirty\n')
    monkeypatch.setattr(versions_module.subprocess, 'check_output', check_output)

    assert concord_version() == '1.2.3-4-gabcdef-dirty'

    check_output.side_effect = OSError('git unavailable')
    assert concord_version() == 'unknown'
