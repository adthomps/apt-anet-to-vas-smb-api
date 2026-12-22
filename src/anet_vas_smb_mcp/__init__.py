"""ANET → VAS SMB Integration/API MCP server."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("anet-vas-smb-mcp")
except PackageNotFoundError:
    __version__ = "0.8.0"
