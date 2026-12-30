"""In-memory scan ledger for one MCP server process.

Holds gathered excerpts and inventory facts so later tools can take a
``scan_id`` instead of re-sending the files JSON. Bounded LRU per MCP
session, TTL 2 hours. The cap leaves room for a ten-folder sample walk
plus follow-up gathers of those same folders.
Secret file contents are never stored; refused paths are kept as names only.
This module does not send a payment and does not persist merchant secrets.
"""

from __future__ import annotations

import contextvars
import json
import secrets
import threading
import time
import weakref
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

MAX_SCANS = 32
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
_SESSION_LOCK = threading.Lock()
_SCANS: OrderedDict[tuple[str, str], ScanRecord] = OrderedDict()
_SESSION_KEY: contextvars.ContextVar[str] = contextvars.ContextVar("anet_vas_session_key", default="")
_SESSION_IDS: weakref.WeakKeyDictionary[Any, str] = weakref.WeakKeyDictionary()


def _session_token(session: Any) -> str:
    with _SESSION_LOCK:
        token = _SESSION_IDS.get(session)
        if token is None:
            token = secrets.token_hex(16)
            try:
                _SESSION_IDS[session] = token
            except TypeError:
                return secrets.token_hex(16)
        return token


def set_session_key(session_key: str) -> None:
    _SESSION_KEY.set(str(session_key or ""))


def current_session_key() -> str:
    explicit = _SESSION_KEY.get()
    if explicit:
        return explicit
    try:
        from mcp.server.lowlevel.server import request_ctx

        request = request_ctx.get()
        session = getattr(request, "session", None)
        if session is not None:
            return f"mcp:{_session_token(session)}"
    except LookupError:
        return ""
    except Exception:  # noqa: BLE001
        return ""
    return ""


def _store_key(scan_id: str) -> tuple[str, str]:
    return (current_session_key(), scan_id)


def _now() -> float:
    return time.monotonic()


def _session_keys_locked(session_key: str) -> list[tuple[str, str]]:
    return [key for key in _SCANS if key[0] == session_key]


def _purge_locked(now: float) -> None:
    expired = [key for key, record in _SCANS.items() if now - record.created_at > TTL_SECONDS]
    for key in expired:
        _SCANS.pop(key, None)
    session = current_session_key()
    while len(_session_keys_locked(session)) > MAX_SCANS:
        oldest = _session_keys_locked(session)[0]
        _SCANS.pop(oldest, None)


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
    scan_id = "scan_" + secrets.token_hex(16)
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
        key = _store_key(scan_id)
        _SCANS[key] = record
        _SCANS.move_to_end(key)
        _purge_locked(record.created_at)
    return scan_id


def update_scan_facts(scan_id: str, facts: dict[str, Any]) -> None:
    """Enrich an existing scan record in place. Missing ids are ignored."""
    record = get_scan(scan_id)
    if record is None:
        return
    with _LOCK:
        record.facts.update(dict(facts or {}))


def get_scan(scan_id: str) -> ScanRecord | None:
    key = str(scan_id or "").strip()
    if not key:
        return None
    now = _now()
    with _LOCK:
        _purge_locked(now)
        store_key = _store_key(key)
        record = _SCANS.get(store_key)
        if record is None:
            return None
        if now - record.created_at > TTL_SECONDS:
            _SCANS.pop(store_key, None)
            return None
        _SCANS.move_to_end(store_key)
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
        f"Unknown or expired `scan_id` {quote_untrusted(scan_id)}. "
        "That id may have been evicted. "
        "Call `gather_anet_excerpts` or `inventory_anet_integration` again, "
        "or pass the same `files` JSON. "
        "Do not treat this reply as an empty unidentified scan."
    )
