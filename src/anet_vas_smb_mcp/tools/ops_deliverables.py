"""Move backlog, PCI transfer packet, cutover runbook, and pointer handoff.

Guidance only. Does not invent merchant counts, transfer steps, or secrets.
Does not send a payment.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from anet_vas_smb_mcp.utils.constants import DATA_TRANSFER


def companion_ids(companions: list[dict[str, Any]] | None) -> set[str]:
    return {str(item.get("id") or "") for item in (companions or [])}


def pci_transfer_packet(companions: list[dict[str, Any]] | None) -> str:
    """List merchant metadata to pull before the official transfer request."""
    ids = companion_ids(companions)
    if "CIM" not in ids and "ARB" not in ids:
        return ""
    named = []
    if "CIM" in ids:
        named.append("CIM")
    if "ARB" in ids:
        named.append("ARB")
    lines = [
        "## PCI data-transfer readiness packet",
        "",
        f"Detected: {', '.join(named)}. Existing profiles and subscriptions need the {DATA_TRANSFER}.",
        "This packet lists metadata to pull from Authorize.Net. Counts stay unanswered until the merchant pulls them.",
        "",
        "Pull from Authorize.Net before opening the Visa Acceptance transfer request:",
        "- Active customer-profile count, when CIM is in use.",
        "- Active subscription count and billing cadence, when ARB is in use.",
        "- Card vs eCheck mix.",
        "- Target cutover date, once the merchant names it.",
        "- Database columns that will hold returned TMS `customerId` / `paymentInstrumentId` and RBS `subscriptionId`.",
        "",
        "PAN export stays outside this MCP. This packet names no transfer API.",
        "",
    ]
    return "\n".join(lines)


def cutover_runbook(refund_window_days: str = "") -> str:
    window = str(refund_window_days or "").strip()
    window_line = (
        f"- Refund window: {window} days, as answered. Pre-cutover Authorize.Net payments stay refundable there until that window closes."
        if window.isdigit()
        else "- Refund window: unanswered. Ask how many days pre-cutover Authorize.Net payments must stay refundable. Do not assume 90."
    )
    return "\n".join(
        [
            "## Cutover, Day-1 monitoring, and decommission",
            "",
            window_line,
            "",
            "### Day-1 alerts",
            "- Spike in HTTP 401 responses (JWT `iat`/`exp`, digest, host, key id).",
            "- Capture-context expiry or `targetOrigins` mismatch.",
            "- Webhook `v-c-signature` failures.",
            "- Residual `api.authorize.net` or `apitest.authorize.net` traffic for new payments.",
            "",
            "### Authorize.Net retirement",
            "- New payments run on VAS SMB only. There is no dual run.",
            "- Keep Authorize.Net refund and void for pre-cutover `transId` values until the refund window closes.",
            "- Keep CIM and ARB on Authorize.Net until the official PCI-compliant data transfer finishes.",
            "- Keep ARB until that transfer finishes and the VAS Subscriptions schedule is live.",
            "- After the window, remove Authorize.Net credentials from the secret store the inventory showed.",
            "- This checklist does not send a payment.",
            "",
        ]
    )


def pointer_handoff(product: str) -> str:
    key = (product or "").strip()
    if key not in {"Simple Checkout", "Invoicing", "Pay by Link"}:
        return ""
    dest = "Pay by Link" if key in {"Simple Checkout", "Pay by Link"} else "Invoicing"
    return "\n".join(
        [
            f"## {dest} handoff to `@visaacceptance/mcp`",
            "",
            "This MCP drafts the move. Live create stays on `@visaacceptance/mcp`.",
            "- Confirm the locked destination. Do not ask the merchant to pick another product.",
            "- Confirm Sandbox vs Production. Do not assume Sandbox.",
            "- Confirm JWT form: P12, shared secret, or REST Client SDK.",
            "- Pass only answered merchant values. Placeholders are not answers.",
            "- Do not create a live link or invoice from this MCP.",
            "",
        ]
    )


_FILE_LINE = re.compile(r"`([^`\n]+:\d+)`")


def plan_file_evidence(plan_text: str) -> list[str]:
    """Collect file:line citations already present on the move plan."""
    seen: list[str] = []
    for match in _FILE_LINE.findall(plan_text or ""):
        if match not in seen:
            seen.append(match)
    return seen[:40]


def export_move_backlog(
    plan_text: str,
    workstreams: list[str] | None = None,
    fmt: str = "markdown",
) -> str:
    """Turn a move plan into copy-paste tickets."""
    kind = (fmt or "markdown").strip().lower() or "markdown"
    if kind not in {"markdown", "csv", "json"}:
        return "# Backlog refused\n\nformat must be markdown, csv, or json."
    ids = list(workstreams or [])
    tickets = []
    order_note = "Keep ARB until the official PCI-compliant data transfer finishes and Subscriptions is live."
    evidence = ", ".join(f"`{item}`" for item in plan_file_evidence(plan_text))
    for index, workstream in enumerate(ids, start=1):
        tickets.append(
            {
                "id": f"MOVE-{index:02d}",
                "title": f"Move workstream: {workstream}",
                "workstream": workstream,
                "depends_on": order_note if workstream == "arb_to_subscriptions" else "",
                "evidence": evidence,
                "sandbox_check": "Run the Sandbox checks listed on the move plan. This MCP does not send a payment.",
            }
        )
    tickets.append(
        {
            "id": f"MOVE-{len(tickets) + 1:02d}",
            "title": "Decommission Authorize.Net after the refund window",
            "workstream": "decommission",
            "depends_on": "Cutover complete and refund window closed.",
            "evidence": evidence,
            "sandbox_check": "Confirm residual Authorize.Net host traffic is gone for new payments.",
        }
    )
    if kind == "json":
        return json.dumps({"tickets": tickets, "plan_excerpt": plan_text[:2000]}, indent=2) + "\n"
    if kind == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf, fieldnames=["id", "title", "workstream", "depends_on", "evidence", "sandbox_check"]
        )
        writer.writeheader()
        writer.writerows(tickets)
        return buf.getvalue()
    lines = [
        "# Move backlog",
        "",
        "- Copy these tickets into Jira, Linear, or GitHub Issues.",
        f"- {order_note}",
        "- This export does not send a payment.",
        "",
    ]
    for ticket in tickets:
        lines.append(f"## {ticket['id']}: {ticket['title']}")
        lines.append("")
        lines.append(f"- Workstream: `{ticket['workstream']}`")
        if ticket["depends_on"]:
            lines.append(f"- Depends on: {ticket['depends_on']}")
        if ticket.get("evidence"):
            lines.append(f"- Evidence: {ticket['evidence']}")
        lines.append(f"- Sandbox: {ticket['sandbox_check']}")
        lines.append("")
    if plan_text.strip():
        lines.append("Plan source is the current `draft_move_plan` reply. File evidence stays on that plan.")
    return "\n".join(lines)


def local_scan_disabled_reply(tool: str) -> str:
    return (
        f"# {tool} refused\n\n"
        "This server is running in read-only streamable-http mode. "
        "Local filesystem scanning, `apply_file_writes`, `read_move_state`, `save_move_state`, and local propose diffs are disabled. "
        "Pass excerpts, or run the stdio server on the developer machine. "
        "This MCP does not send a payment."
    )


def is_local_source(source: str) -> bool:
    text = (source or "").strip()
    if not text:
        return False
    lowered = text.lower()
    if lowered.startswith("https://github.com/") or lowered.startswith("https://raw.githubusercontent.com/"):
        return False
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        return Path(text).exists()
    return True
