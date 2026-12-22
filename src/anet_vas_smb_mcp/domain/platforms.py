"""Platform plugin detection for e-commerce and accounting connectors.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.utils.catalog import load_move_catalog
from anet_vas_smb_mcp.utils.scan import strip_comments


def _match(blob: str, signal: str) -> bool:
    """Whole-identifier match. A signal that contains `_` also matches a longer
    identifier of the same family (WC_Gateway_Authorize_Net matches WC_Gateway_Authorize_Net_CIM)."""
    if not signal:
        return False
    tail = r"(?![A-Za-z0-9])" if "_" in signal or "-" in signal else r"(?![A-Za-z0-9_])"
    return bool(re.search(rf"(?i)(?<![A-Za-z0-9_]){re.escape(signal)}{tail}", blob))


def _disabled(blob: str, signal: str) -> bool:
    """True when the module shows only as disabled (`'Magento_X' => 0` / `"Magento_X": 0`)."""
    off = re.search(rf"""['"]{re.escape(signal)}['"]\s*(?:=>|:)\s*(?:0|false)\b""", blob, re.I)
    on = re.search(rf"""['"]{re.escape(signal)}['"]\s*(?:=>|:)\s*(?:1|true)\b""", blob, re.I)
    return bool(off) and not on


def detect_platforms(blob: str, paths: list[str] | None = None) -> list[dict[str, Any]]:
    """Find e-commerce or accounting platforms and whether their Authorize.Net module shows.

    A plugin swap needs the platform AND its Authorize.Net module, active. A module listed as
    disabled (`=> 0`) is "installed but disabled". A custom accounting connector that calls
    Authorize.Net is code, not a plugin swap.
    """
    if paths:
        cleaned = blob
        for path in paths:
            cleaned = strip_comments(cleaned, str(path))
        haystack = cleaned + "\n" + "\n".join(paths)
    else:
        haystack = strip_comments(blob, "")
    found: list[dict[str, Any]] = []
    for row in (load_move_catalog().get("platforms") or {}).get("rows") or []:
        platform_hits = [s for s in row.get("platform_signals") or [] if _match(haystack, str(s))]
        if not platform_hits:
            continue
        module_hits = [s for s in row.get("anet_module_signals") or [] if _match(haystack, str(s))]
        active = [s for s in module_hits if not _disabled(haystack, str(s))]
        disabled = [s for s in module_hits if s not in active]
        connector_hits = [s for s in row.get("custom_connector_signals") or [] if _match(haystack, str(s))]
        products = row.get("module_products") or {}
        module_product = next((products[s] for s in active if s in products), "")
        found.append(
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "platform_signals": platform_hits,
                "anet_module_signals": active,
                "anet_module_shown": bool(active),
                "anet_module_disabled": bool(disabled) and not active,
                "disabled_module_signals": disabled,
                "custom_connector": bool(connector_hits),
                "custom_connector_note": row.get("custom_connector_note") or "",
                "module_product": module_product,
                "module_note": row.get("module_note") or "",
                "replacement": row.get("replacement"),
                "url": row.get("url") or "",
                "status": row.get("status"),
            }
        )
    return found


def platform_blob(facts: dict[str, Any]) -> str:
    """Code (docs left out) with disabled-module lines kept, so a disabled module reads as disabled."""
    raw = facts.get("code_blob") if "code_blob" in facts else facts.get("blob")
    return str(raw or "")


def _mark_plugin_method(facts: dict[str, Any]) -> None:
    platforms = detect_platforms(platform_blob(facts), list(facts.get("paths") or []))
    facts["plugin_method_unnamed"] = any(
        item.get("anet_module_shown") and not item.get("module_product") for item in platforms
    )
