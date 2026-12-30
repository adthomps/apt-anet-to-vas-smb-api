"""Opt-in machine-readable channel for tool replies.

When ``ANET_VAS_STRUCTURED=1`` is set in the server environment, the inventory,
plan, gather, and discovery-report replies end with one fenced ``json`` block
that carries a few machine fields (product, platforms, language, companions,
workstreams, open question ids, refused secret paths). The markdown above the
block does not change. With the variable unset, nothing is appended.

The block is small and coordinate-free on purpose: no line numbers, no file
offsets, no merchant values. Later work can add keys; readers must ignore keys
they do not know. Secret values never go in the block; refused secret paths are
listed by path name only.
"""

from __future__ import annotations

import contextvars
import json
import os
from typing import Any, Iterable

from anet_vas_smb_mcp.domain.destination import destination_id
from anet_vas_smb_mcp.domain.notices import notice_flags
from anet_vas_smb_mcp.domain.platforms import detect_platforms, platform_blob
from anet_vas_smb_mcp.utils.questionnaire import walk_product
from anet_vas_smb_mcp.utils.workstreams import workstream_ids

STRUCTURED_ENV = "ANET_VAS_STRUCTURED"
STRUCTURED_MARKER = "anet_vas_structured"
STRUCTURED_VERSION = 1
_LAST_STRUCTURED: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "anet_vas_structured_fields", default=None
)

# Primary product -> the workstream that replaces it.
PRODUCT_WORKSTREAMS = {
    "SIM": "checkout",
    "DPM": "checkout",
    "SIM and DPM": "checkout",
    "Accept.js": "checkout",
    "Accept Hosted": "checkout",
    "Simple Checkout": "checkout",
    "Relay Response": "checkout",
    "AIM": "server_charge",
    "ANET API": "server_charge",
    "Silent Post": "webhooks",
}

# Detected companion id -> workstream.
COMPANION_WORKSTREAMS = {
    "CIM": "cim_to_tms",
    "ARB": "arb_to_subscriptions",
    "reporting": "reporting",
    "wallets": "wallets",
    "payer_authentication": "payer_auth",
}


def structured_enabled() -> bool:
    return os.getenv(STRUCTURED_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def derive_workstreams(
    product: str,
    companions: Iterable[dict[str, Any]] | None,
    platforms: Iterable[dict[str, Any]] | None,
    legacy_refund_notice: bool,
) -> list[str]:
    """Workstreams the current reply covers, derived from what detection already found."""
    found: list[str] = []

    def add(name: str) -> None:
        if name and name not in found:
            found.append(name)

    add(PRODUCT_WORKSTREAMS.get(product, ""))
    for item in companions or []:
        add(COMPANION_WORKSTREAMS.get(str(item.get("id") or ""), ""))
    if any(item.get("anet_module_shown") for item in platforms or []):
        add("plugin_swap")
    if legacy_refund_notice:
        add("anet_refund_only")
    return found


def _workstreams(
    product: str,
    facts: dict[str, Any],
    companions: list[dict[str, Any]],
    platforms: list[dict[str, Any]],
    legacy_notice: bool,
    answers: dict[str, Any] | None,
) -> list[str]:
    """Workstreams from the same detector the plan renders; the old derivation when no excerpts."""
    if facts.get("items") or facts.get("blob"):
        return workstream_ids(product, facts, companions, answers)
    return derive_workstreams(product, companions, platforms, legacy_notice)


def summary_fields(
    product: str,
    facts: dict[str, Any],
    companions: list[dict[str, Any]] | None,
    questions: list[dict[str, Any]] | None,
    refused: list[str] | None = None,
    answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Common machine fields for inventory, plan, and report replies."""
    companions = companions or []

    platforms = detect_platforms(platform_blob(facts), list(facts.get("paths") or []))
    legacy_notice = notice_flags(product, companions)["legacy_refund"]

    dest_product = walk_product(str(facts.get("code_product") or product or ""), answers)
    dest = destination_id(dest_product, facts, answers=answers) if dest_product and dest_product != "unidentified" else destination_id("", facts, answers=answers)
    # Reporting-only code is not a payment integration: the eval's `product` stays null and
    # `detected_integration` names what was found. Accept Customer is a named integration
    # locked to TMS REST manage, with no payment action.
    # ARB-only code is not a charge product: the eval's `product` stays null and
    # `detected_integration` names ARB. Destination locks to Subscriptions REST.
    payment_product = None if product in {"Reporting", "ARB", "unidentified", ""} else product
    return {
        "product": payment_product,
        "detected_integration": product or None,
        "destination_id": dest or None,
        "platforms": [str(item.get("id")) for item in platforms],
        "platform_module_shown": [str(item.get("id")) for item in platforms if item.get("anet_module_shown")],
        "language": str(facts.get("language") or "") or None,
        "companions": [str(item.get("id")) for item in companions],
        "workstreams": _workstreams(product, facts, companions, platforms, legacy_notice, answers),
        # Needed-to-start questions; the rest wait for go-live (see go_live_question_ids).
        "open_question_ids": [str(item.get("id")) for item in questions or [] if item.get("stage", "start") == "start"],
        "go_live_question_ids": [str(item.get("id")) for item in questions or [] if item.get("stage") == "go_live"],
        "secret_refusals": sorted(str(path) for path in refused or []),
        "multi_tenant": bool(facts.get("multi_tenant")),
    }


def structured_block(kind: str, fields: dict[str, Any]) -> str:
    """Return the fenced block text (leading blank line included)."""
    payload = {STRUCTURED_MARKER: STRUCTURED_VERSION, "kind": kind}
    payload.update(fields)
    return "\n\n```json\n" + json.dumps(payload, sort_keys=False, ensure_ascii=True) + "\n```\n"


def remember_structured(kind: str, fields: dict[str, Any]) -> None:
    payload = {STRUCTURED_MARKER: STRUCTURED_VERSION, "kind": kind}
    payload.update(fields)
    _LAST_STRUCTURED.set(payload)


def take_structured() -> dict[str, Any] | None:
    payload = _LAST_STRUCTURED.get()
    _LAST_STRUCTURED.set(None)
    return payload


def restore_structured(payload: dict[str, Any] | None) -> None:
    """Put a worker-thread payload back on the event-loop ContextVar."""
    _LAST_STRUCTURED.set(payload)


def call_with_structured(fn: Any, *args: Any, **kwargs: Any) -> tuple[Any, dict[str, Any] | None]:
    """Run ``fn`` and return its result plus any structured fields it stored."""
    result = fn(*args, **kwargs)
    return result, take_structured()


def maybe_append(text: str, kind: str, fields: dict[str, Any]) -> str:
    remember_structured(kind, fields)
    if not structured_enabled():
        return text
    return text + structured_block(kind, fields)


def extract_blocks(text: str) -> list[dict[str, Any]]:
    """Parse every structured block in a reply (used by the eval harness and tests)."""
    blocks: list[dict[str, Any]] = []
    marker = "```json\n"
    start = 0
    while True:
        idx = text.find(marker, start)
        if idx < 0:
            break
        body_start = idx + len(marker)
        end = text.find("\n```", body_start)
        if end < 0:
            break
        body = text[body_start:end]
        start = end + 4
        if STRUCTURED_MARKER not in body:
            continue
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get(STRUCTURED_MARKER):
            blocks.append(data)
    return blocks
