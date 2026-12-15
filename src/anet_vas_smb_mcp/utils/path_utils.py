"""Filesystem helpers for local cache and logs (stdio-safe)."""

from __future__ import annotations

from pathlib import Path

from anet_vas_smb_mcp.utils.constants import PathConstants


def get_app_home(base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        return Path(base_dir)
    return Path.home() / PathConstants.APP_HOME_DIR_NAME


def get_logs_dir(base_dir: Path | None = None) -> Path:
    return get_app_home(base_dir) / PathConstants.LOGS_DIR_NAME


def get_cache_dir(base_dir: Path | None = None) -> Path:
    return get_app_home(base_dir) / PathConstants.CACHE_DIR_NAME


def ensure_app_directories(base_dir: Path | None = None) -> Path:
    home = get_app_home(base_dir)
    get_logs_dir(base_dir).mkdir(parents=True, exist_ok=True)
    get_cache_dir(base_dir).mkdir(parents=True, exist_ok=True)
    return home
