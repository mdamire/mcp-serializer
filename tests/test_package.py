import importlib
from importlib import metadata

import pytest

import mcp_serializer


def test_version_matches_installed_package():
    try:
        expected = metadata.version("mcp-serializer")
    except metadata.PackageNotFoundError:
        pytest.skip("mcp-serializer is not installed")
    assert mcp_serializer.__version__ == expected


def test_version_falls_back_when_not_installed(monkeypatch):
    def not_installed(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", not_installed)
    try:
        reloaded = importlib.reload(mcp_serializer)
        assert reloaded.__version__ == "0.0.0"
    finally:
        monkeypatch.undo()
        importlib.reload(mcp_serializer)


def test_no_placeholder_metadata():
    assert not hasattr(mcp_serializer, "__author__")
    assert not hasattr(mcp_serializer, "__email__")
