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

def known_catalog_endpoints() -> list[str]:
    """Return method-and-path names already listed in the bundled catalogs."""
    names: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        text = " ".join(str(value).split())
        if not text or text in seen:
            return
        seen.add(text)
        names.append(text)

    catalog = load_api_catalog()
    for api in catalog.get("apis") or []:
        for endpoint in api.get("key_endpoints") or []:
            add(str(endpoint))
    guidance = load_guidance_catalog()
    for sample in guidance.get("samples") or []:
        method = str(sample.get("method") or "").strip()
        path = str(sample.get("path") or "").strip()
        if method and path:
            add(f"{method} {path}")
        elif path:
            add(path)
    return names


def looks_like_catalog_endpoint(topic: str) -> bool:
    text = topic.strip()
    if not text:
        return False
    upper = text.upper()
    return text.startswith("/") or upper.startswith(
        ("GET /", "POST /", "PUT /", "PATCH /", "DELETE /")
    )


@lru_cache(maxsize=1)
def load_move_catalog() -> dict[str, Any]:
    """VAS SMB package, platform plugin replacements, enhancements, and audiences."""
    package = "anet_vas_smb_mcp.config"
    with resources.files(package).joinpath("move_catalog.json").open("r", encoding="utf-8") as handle:
        return json.load(handle)
