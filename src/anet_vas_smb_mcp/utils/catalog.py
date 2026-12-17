"""Load bundled ANET → VAS API / migration catalog."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any


@lru_cache(maxsize=1)
def load_api_catalog() -> dict[str, Any]:
    package = "anet_vas_smb_mcp.config"
    with resources.files(package).joinpath("api_catalog.json").open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=1)
def load_guidance_catalog() -> dict[str, Any]:
    package = "anet_vas_smb_mcp.config"
    with resources.files(package).joinpath("guidance_catalog.json").open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=1)
def load_catalog_endpoints() -> dict[str, Any]:
    package = "anet_vas_smb_mcp.config"
    with resources.files(package).joinpath("catalog_endpoints.json").open("r", encoding="utf-8") as handle:
        return json.load(handle)
