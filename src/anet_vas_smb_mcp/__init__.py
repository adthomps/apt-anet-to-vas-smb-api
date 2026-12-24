"""ANET → VAS SMB Integration/API MCP server."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

_FALLBACK_VERSION = "0.8.0"


def _checkout_version() -> str:
    """Read pyproject.toml when this package is imported from a source checkout."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        pyproject = parent / "pyproject.toml"
        package_dir = parent / "src" / "anet_vas_smb_mcp"
        if pyproject.is_file() and package_dir.is_dir():
            for line in pyproject.read_text(encoding="utf-8").splitlines():
                if line.startswith("version = "):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
            break
    return ""


try:
    INSTALLED_VERSION = version("anet-vas-smb-mcp")
except PackageNotFoundError:
    INSTALLED_VERSION = ""

CHECKOUT_VERSION = _checkout_version()
__version__ = CHECKOUT_VERSION or INSTALLED_VERSION or _FALLBACK_VERSION
