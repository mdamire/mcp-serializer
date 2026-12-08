"""MCP Serializer - A serialization library for Model Context Protocol."""

from importlib.metadata import PackageNotFoundError, version

# The version comes from the installed package (pyproject.toml), so it can't
# drift from the release.
try:
    __version__ = version("mcp-serializer")
except PackageNotFoundError:  # running from a source tree that isn't installed
    __version__ = "0.0.0"

__all__ = []
