"""Tool handler modules.

Handlers load on attribute access so importing one handler does not import
every other handler through this package.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_HANDLER_MODULES = {
    "BlueprintToolHandler": "anet_vas_smb_mcp.tools.blueprint_tools",
    "CoverageToolHandler": "anet_vas_smb_mcp.tools.coverage_tools",
    "InventoryToolHandler": "anet_vas_smb_mcp.tools.inventory_tools",
    "LiveApiToolHandler": "anet_vas_smb_mcp.tools.live_api_tools",
    "MigrationToolHandler": "anet_vas_smb_mcp.tools.migration_tools",
    "MoveToolHandler": "anet_vas_smb_mcp.tools.move_tools",
    "SupervisedToolHandler": "anet_vas_smb_mcp.tools.supervised_tools",
}

_SUBMODULES = {
    "audience_reports",
    "blueprint_tools",
    "catalog_endpoint",
    "coverage_tools",
    "inventory_tools",
    "live_api_tools",
    "migration_tools",
    "move_tools",
    "supervised_tools",
}

__all__ = [
    "BlueprintToolHandler",
    "CoverageToolHandler",
    "InventoryToolHandler",
    "LiveApiToolHandler",
    "MigrationToolHandler",
    "MoveToolHandler",
    "SupervisedToolHandler",
]


def __getattr__(name: str) -> Any:
    if name in _HANDLER_MODULES:
        module = import_module(_HANDLER_MODULES[name])
        value = getattr(module, name)
        globals()[name] = value
        return value
    if name in _SUBMODULES:
        module = import_module(f"{__name__}.{name}")
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
