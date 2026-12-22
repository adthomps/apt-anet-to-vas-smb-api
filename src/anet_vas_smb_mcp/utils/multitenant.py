"""Multi-tenant (SaaS / partner platform) signals and the plan section for them.

A multi-tenant platform holds one Authorize.Net login id and transaction key per
tenant (merchant, account, shop) and looks them up per request. The move then is
per tenant: each tenant gets its own VAS SMB JWT credentials, tenants move one at
a time, and each tenant keeps its Authorize.Net keys for refunds only until its
own last refund window closes.

Nothing here invents a VAS boarding API. Boarding stays a question with a pointer
to the partner team. No network, no payment.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.utils.constants import DATA_TRANSFER
from anet_vas_smb_mcp.utils.scan import format_locations, locate

_CRED = r"(?:api_?)?login_?id|transaction_?key|trans_?key|tran_?key"
# A credential column declared in an ORM model or a SQL schema.
CREDENTIAL_COLUMN = re.compile(
    rf"(?i)\b\w*(?:{_CRED})\w*\s*(?:=\s*(?:Column|mapped_column|models\.\w+Field|db\.Column)\s*\("
    rf"|:\s*Mapped\[)"
    rf"|^\s*\w*(?:{_CRED})\w*\s+(?:TEXT|VARCHAR|CHAR|BYTEA|BLOB|VARBINARY|NVARCHAR|STRING)\b"
    rf"|\bt\.(?:string|text|binary)\s+:\w*(?:{_CRED})\w*"
    rf"|\$table->(?:string|text|binary)\(\s*['\"]\w*(?:{_CRED})\w*",
    re.M,
)
# A tenant / merchant / account key on the same line as an Authorize.Net credential.
TENANT_WORD = (
    r"\btenant|\bsub_?merchant|\bmerchants\b|\bmerchant_?id\b|\baccount_?id\b|\bshop_?id\b"
    r"|\bstore_?id\b|\bper[-_ ](?:merchant|tenant|account)"
)
TENANT_CREDENTIAL = re.compile(rf"(?i)(?:{TENANT_WORD}).*(?:{_CRED})|(?:{_CRED}).*(?:{TENANT_WORD})")
# A loop over merchants or tenants in a file that also handles Authorize.Net credentials.
TENANT_LOOP = re.compile(r"(?i)\bfor(?:each)?\s*\(?\s*\$?\w+\s+(?:in|of|as)\s+\$?[\w.]*(?:tenants|merchants|accounts)\b")
CREDENTIAL_WORD = re.compile(rf"(?i)(?:{_CRED})|merchantAuthentication")
# Authorize.Net solution id in SDK, JSON, and XML forms.
ANET_SOLUTION_ID = (
    r"solution\.id\b|\bsetSolution\b|<solution>\s*<id>|\bsolutionType\b|[\"']solution[\"']\s*:\s*\{\s*[\"']id[\"']"
)
# Onboarding / settings screen that collects Authorize.Net credentials from a tenant.
ONBOARDING = re.compile(
    rf"(?i)(?:onboard|settings|connect|credential|signup|setup)\w*.*(?:{_CRED})|(?:{_CRED}).*(?:onboard|paste|enter)"
)

SOLUTION_ID_NOTE = (
    "An Authorize.Net solution ID is not a VAS SMB `clientReferenceInformation.partner.solutionId`. "
    "Ask the partner team for the VAS one; do not reuse the Authorize.Net value."
)
PER_TRANSACTION_QUESTIONS = ("amount", "currency", "country")


def detect_multi_tenant(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Return ``{multi_tenant, locations, onboarding, solution_id}`` from excerpts (path:line)."""
    items = list(items or [])
    columns = locate(items, CREDENTIAL_COLUMN, limit=8)
    scoped = locate(items, TENANT_CREDENTIAL, limit=8)
    with_creds = [item for item in items if CREDENTIAL_WORD.search(str(item.get("excerpt") or ""))]
    loops = locate(with_creds, TENANT_LOOP, limit=4)
    locations: list[dict[str, Any]] = []
    for loc in columns + scoped + loops:
        if loc not in locations:
            locations.append(loc)
    multi = bool(locations)
    return {
        "multi_tenant": multi,
        "locations": locations[:8],
        "onboarding": locate(items, ONBOARDING, limit=4) if multi else [],
        "solution_id": locate(items, ANET_SOLUTION_ID, limit=4),
    }


def multi_tenant_plan_lines(facts: dict[str, Any], heading: str = "##") -> list[str]:
    """The per-tenant move section for ``draft_migration_plan`` and the ISV discovery report."""
    if not facts.get("multi_tenant"):
        return []
    stores = list(facts.get("secret_stores") or [])
    store = ", ".join(f"`{name}`" for name in stores) if stores else "the store the platform already uses (not shown: ask)"
    lines = [
        "",
        f"{heading} Multi-tenant move (per tenant)",
        "",
        "- The code holds Authorize.Net credentials per tenant (merchant, account, or shop). "
        "The move is per tenant, not one switch for the whole platform.",
    ]
    found = format_locations(list(facts.get("multi_tenant_locations") or []))
    if found:
        lines.append(f"- Per-tenant credential signals: {found}")
    lines.extend(
        [
            "- Per-tenant VAS SMB JWT credentials. One row per tenant, kept in the platform's existing secret store; "
            "never a new secret-file layout:",
            "",
            "  | Tenant | Organization ID | Key ID | Shared secret (or P12, per the JWT form) | Stored in |",
            "  | --- | --- | --- | --- | --- |",
            f"  | each tenant | (from that tenant's VAS SMB account) | (from that tenant) | (secret; never printed) | {store} |",
            "",
            "- Replace the onboarding or settings screen that collects an Authorize.Net API login id and transaction key "
            "with a VAS SMB credential or boarding flow that stores the tenant's Organization ID, Key ID, and key material.",
        ]
    )
    onboarding = format_locations(list(facts.get("multi_tenant_onboarding") or []))
    if onboarding:
        lines.append(f"  - Onboarding signals: {onboarding}")
    lines.extend(
        [
            "- Ask whether VAS SMB boarding or partner onboarding of your merchants is in scope. "
            "This MCP has no boarding API in its catalog and does not invent one; ask the partner team for the official "
            "partner onboarding documentation.",
            "- Move tenants one at a time: a pilot tenant first in Sandbox, then in Production, then the rest. "
            "Each tenant's new payments go to one gateway only; there is no dual run.",
            "- Keep each tenant's Authorize.Net keys for refund-only use until that tenant's last refund window closes, "
            "then delete them from the secret store.",
            f"- Stored cards or subscriptions on a tenant's Authorize.Net account need the {DATA_TRANSFER}, per tenant.",
            f"- {SOLUTION_ID_NOTE}",
            "- Amount, currency, and country are per transaction (and per tenant) on a multi-tenant platform. "
            "They come from the tenant's order, not from one fixed value.",
        ]
    )
    solution = format_locations(list(facts.get("anet_solution_id_locations") or []))
    if solution:
        lines.append(f"- Authorize.Net solution id found at: {solution}")
    return lines
