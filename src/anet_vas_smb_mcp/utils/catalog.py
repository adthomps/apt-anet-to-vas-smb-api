"""Load bundled ANET → VAS API / migration catalog."""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from importlib import resources
from typing import Any

from anet_vas_smb_mcp.config.schemas import CATALOG_MODELS


def _read_catalog(name: str) -> dict[str, Any]:
    package = "anet_vas_smb_mcp.config"
    with resources.files(package).joinpath(name).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    model = CATALOG_MODELS[name]
    model.model_validate(data)
    return data


@lru_cache(maxsize=1)
def _api_catalog() -> dict[str, Any]:
    return _read_catalog("api_catalog.json")


@lru_cache(maxsize=1)
def _guidance_catalog() -> dict[str, Any]:
    return _read_catalog("guidance_catalog.json")


@lru_cache(maxsize=1)
def _catalog_endpoints() -> dict[str, Any]:
    return _read_catalog("catalog_endpoints.json")


@lru_cache(maxsize=1)
def _move_catalog() -> dict[str, Any]:
    return _read_catalog("move_catalog.json")


def load_api_catalog() -> dict[str, Any]:
    return copy.deepcopy(_api_catalog())


def load_guidance_catalog() -> dict[str, Any]:
    return copy.deepcopy(_guidance_catalog())


def load_catalog_endpoints() -> dict[str, Any]:
    return copy.deepcopy(_catalog_endpoints())


def load_move_catalog() -> dict[str, Any]:
    """VAS SMB package, platform plugin replacements, enhancements, and audiences."""
    return copy.deepcopy(_move_catalog())


load_api_catalog.cache_clear = _api_catalog.cache_clear  # type: ignore[attr-defined]
load_guidance_catalog.cache_clear = _guidance_catalog.cache_clear  # type: ignore[attr-defined]
load_catalog_endpoints.cache_clear = _catalog_endpoints.cache_clear  # type: ignore[attr-defined]
load_move_catalog.cache_clear = _move_catalog.cache_clear  # type: ignore[attr-defined]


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
