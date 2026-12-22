"""Move notices and rough size labels derived from inventory facts."""

from __future__ import annotations

from typing import Any

from anet_vas_smb_mcp.utils.catalog import load_move_catalog

SIZE_BY_PRODUCT = {
    "SIM": "medium",
    "DPM": "medium",
    "SIM and DPM": "medium",
    "Accept Hosted": "medium",
    "Accept.js": "medium",
    "AIM": "medium",
    "ANET API": "medium",
    "Simple Checkout": "small",
    "Invoicing": "small",
    "Silent Post": "small",
    "Relay Response": "small",
}


def notice_flags(product: str, companions: list[dict[str, Any]]) -> dict[str, bool]:
    companion_ids = {str(item.get("id") or "") for item in companions or []}
    return {
        "stored_card_data": bool(companion_ids.intersection({"CIM", "ARB"})),
        "legacy_refund": product != "unidentified" or bool(companion_ids),
    }


def notice_lines(product: str, companions: list[dict[str, Any]]) -> list[str]:
    catalog = load_move_catalog()
    flags = notice_flags(product, companions)
    lines: list[str] = []
    if flags["stored_card_data"]:
        lines.append(f"- Stored card data: {catalog['stored_data_notice']}")
    if flags["legacy_refund"]:
        lines.append(f"- Authorize.Net payments after cutover: {catalog['legacy_refund_notice']}")
    return lines


def product_size(product: str, companions: list[dict[str, Any]], platforms: list[dict[str, Any]]) -> str:
    if any(item["anet_module_shown"] for item in platforms):
        return "small (plugin swap)"
    size = SIZE_BY_PRODUCT.get(product, "unknown until the product is identified")
    ids = {str(item.get("id") or "") for item in companions or []}
    if ids.intersection({"CIM", "ARB"}):
        what = {
            frozenset({"CIM"}): "stored-card changes",
            frozenset({"ARB"}): "subscription changes",
        }.get(frozenset(ids.intersection({"CIM", "ARB"})), "stored-card and subscription changes")
        size = f"large ({what}, plus the separate data transfer)"
    return size
