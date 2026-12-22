"""In-memory scan ledger for one MCP server process.

Holds gathered excerpts and inventory facts so later tools can take a
``scan_id`` instead of re-sending the files JSON. Bounded LRU, TTL 2 hours.
Secret file contents are never stored; refused paths are kept as names only.
This module does not send a payment and does not persist merchant secrets.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name

MAX_SCANS = 16
TTL_SECONDS = 2 * 60 * 60


@dataclass
class ScanRecord:
    scan_id: str
    files_json: str
    facts: dict[str, Any]
    target: str
    mode: str
    refused: list[str] = field(default_factory=list)
    created_at: float = 0.0


_LOCK = threading.Lock()
_SCANS: OrderedDict[str, ScanRecord] = OrderedDict()


def _now() -> float:
    return time.monotonic()


def _purge_locked(now: float) -> None:
    expired = [key for key, record in _SCANS.items() if now - record.created_at > TTL_SECONDS]
    for key in expired:
        _SCANS.pop(key, None)
    while len(_SCANS) > MAX_SCANS:
        _SCANS.popitem(last=False)


def _safe_files_json(files_json: str) -> str:
    """Drop secret-path excerpts. Keep path names only when a secret path slipped in."""
    raw = (files_json or "").strip()
    if not raw:
        return "[]"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "[]"
    if isinstance(data, dict):
        data = data.get("files") or data.get("items") or []
    if not isinstance(data, list):
        return "[]"
    kept: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if is_secret_path_name(path) or item.get("refused"):
            continue
        kept.append({"path": path, "excerpt": str(item.get("excerpt") or "")})
    return json.dumps(kept, ensure_ascii=True)


def remember_scan(
    *,
    files_json: str,
    facts: dict[str, Any] | None = None,
    target: str = "",
    mode: str = "",
    refused: list[str] | None = None,
) -> str:
    """Store one scan and return its ``scan_id``."""
    scan_id = "scan_" + secrets.token_hex(3)
    record = ScanRecord(
        scan_id=scan_id,
        files_json=_safe_files_json(files_json),
        facts=dict(facts or {}),
        target=str(target or ""),
        mode=str(mode or ""),
        refused=[str(path) for path in (refused or []) if str(path).strip()],
        created_at=_now(),
    )
    with _LOCK:
        _purge_locked(record.created_at)
        _SCANS[scan_id] = record
        _SCANS.move_to_end(scan_id)
        _purge_locked(record.created_at)
    return scan_id


def get_scan(scan_id: str) -> ScanRecord | None:
    key = str(scan_id or "").strip()
    if not key:
        return None
    now = _now()
    with _LOCK:
        _purge_locked(now)
        record = _SCANS.get(key)
        if record is None:
            return None
        if now - record.created_at > TTL_SECONDS:
            _SCANS.pop(key, None)
            return None
        _SCANS.move_to_end(key)
        return record


def scan_count() -> int:
    with _LOCK:
        _purge_locked(_now())
        return len(_SCANS)


def clear_scans() -> None:
    """Drop every stored scan. Tests use this."""
    with _LOCK:
        _SCANS.clear()


def scan_missing_reply(scan_id: str) -> str:
    return (
        "# Scan refused\n\n"
        f"Unknown or expired `scan_id` `{scan_id}`. "
        "Call `gather_anet_excerpts` or `inventory_anet_integration` again, "
        "or pass the same `files` JSON."
    )
