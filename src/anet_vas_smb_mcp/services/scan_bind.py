"""Resolve tool ``files`` from an explicit JSON payload or a session ``scan_id``.

Explicit ``files`` win when both are passed. An unknown ``scan_id`` falls back
to ``files`` when those were passed. This module does not send a payment.
"""

from __future__ import annotations

from anet_vas_smb_mcp.services.session_store import get_scan, scan_missing_reply


def bind_files(files: str = "", scan_id: str = "") -> str:
    """Return files JSON, or a refusal when ``scan_id`` cannot be resolved."""
    explicit = (files or "").strip()
    key = (scan_id or "").strip()
    if explicit:
        return files
    if not key:
        return files or ""
    record = get_scan(key)
    if record is None:
        return scan_missing_reply(key)
    return record.files_json


def bind_failed(bound: str) -> bool:
    return bound.startswith("# Scan refused")
