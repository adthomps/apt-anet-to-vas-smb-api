"""Move-level views over an inventory: VAS SMB package fit, platform plugin swaps,
optional enhancements, and a discovery report shaped for five audiences.

Everything here reads the same excerpt facts as `inventory_anet_integration`.
Nothing here opens a network connection, sends a payment, or invents a merchant value.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp.utils.redact import mask_text
from anet_vas_smb_mcp.tools.inventory_tools import (
    _collect_facts,
    _detect_companions,
    _detect_product,
    _open_questions,
    grouped_question_lines,
    platform_blob,
    _parse_files,
)
from anet_vas_smb_mcp.utils.catalog import load_move_catalog
from anet_vas_smb_mcp.utils.structured import maybe_append, structured_enabled, summary_fields

AUDIENCE_ALIASES = {
    "": "merchant_developer",
    "developer": "merchant_developer",
    "dev": "merchant_developer",
    "merchant_developer": "merchant_developer",
    "merchant developer": "merchant_developer",
    "isv": "isv_developer",
    "isv_developer": "isv_developer",
    "platform": "isv_developer",
    "partner": "isv_developer",
    "sales": "sales_engineer",
    "se": "sales_engineer",
    "sales_engineer": "sales_engineer",
    "solutions_engineer": "sales_engineer",
    "solutions engineer": "sales_engineer",
    "owner": "merchant_owner",
    "merchant": "merchant_owner",
    "merchant_owner": "merchant_owner",
    "business": "merchant_owner",
    "support": "support",
    "onboarding": "support",
}

SIZE_BY_PRODUCT = {
    "SIM": "medium",
    "DPM": "medium",
    "SIM and DPM": "medium",
    "Accept Hosted": "medium",
    "Accept.js": "medium",
    "AIM": "medium",
    "Simple Checkout": "small",
    "Invoicing": "small",
    "Silent Post": "small",
    "Relay Response": "small",
}

PLAIN_PRODUCT = {
    "SIM": "a hosted payment form (SIM)",
    "DPM": "a payment form on the merchant's own page (DPM)",
    "SIM and DPM": "a hosted and self-hosted payment form (SIM and DPM)",
    "Accept Hosted": "the Authorize.Net hosted payment page (Accept Hosted)",
    "Accept.js": "card capture in the browser (Accept.js)",
    "AIM": "a direct server-to-server payment API (AIM or the XML/JSON API)",
    "Simple Checkout": "payment buttons or links (Simple Checkout)",
    "Invoicing": "emailed invoices (Invoicing)",
    "Silent Post": "background payment notifications (Silent Post)",
    "Relay Response": "a return page after payment (Relay Response)",
}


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


def normalize_audience(value: str) -> str:
    return AUDIENCE_ALIASES.get((value or "").strip().lower(), "")


def detect_platforms(blob: str, paths: list[str] | None = None) -> list[dict[str, Any]]:
    """Find e-commerce or accounting platforms and whether their Authorize.Net module shows.

    A plugin swap needs the platform AND its Authorize.Net module, active. A module listed as
    disabled (`=> 0`) is "installed but disabled". A custom accounting connector that calls
    Authorize.Net is code, not a plugin swap.
    """
    haystack = blob + "\n" + "\n".join(paths or [])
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


def package_fit(product: str, companions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map each detected product and companion to VAS SMB package capabilities."""
    package = load_move_catalog().get("vas_smb_package") or {}
    names = {row["id"]: row["name"] for row in package.get("capabilities") or []}
    fit = package.get("product_fit") or {}
    rows: list[dict[str, Any]] = []
    items = []
    if product and product != "unidentified":
        items.append(product)
    items.extend(str(item.get("id") or "") for item in companions or [])
    for item in items:
        if not item:
            continue
        caps = fit.get(item)
        if item in {"AVS", "CVV"}:
            if product and product != "unidentified":
                # Companions stay on the locked checkout path of the current integration.
                caps = fit.get(product) or caps
            else:
                rows.append(
                    {
                        "item": item,
                        "capabilities": ["card-payment path of the current integration"],
                        "status": "in_package",
                    }
                )
                continue
        if caps is None:
            rows.append({"item": item, "capabilities": [], "status": "unknown"})
        elif not caps:
            rows.append({"item": item, "capabilities": [], "status": "confirm_entitlement"})
        else:
            rows.append({"item": item, "capabilities": [names.get(c, c) for c in caps], "status": "in_package"})
    return rows


def suggest_enhancement_rows(
    product: str,
    companions: list[dict[str, Any]],
    facts: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    catalog = load_move_catalog()
    names = {row["id"]: row["name"] for row in (catalog.get("vas_smb_package") or {}).get("capabilities") or []}
    companion_ids = {str(item.get("id") or "") for item in companions or []}
    facts = facts or {}
    answers = answers or {}
    webhook_needed = str(answers.get("fulfillment_needs_webhook") or "").strip().lower() in {"webhook", "yes"}
    rows: list[dict[str, Any]] = []
    for row in (catalog.get("enhancements") or {}).get("rows") or []:
        row_id = str(row.get("id") or "")
        when_products = row.get("when_products")
        when_companions = row.get("when_companions")
        if when_products and product not in when_products:
            continue
        if when_companions and not companion_ids.intersection(when_companions):
            continue
        if companion_ids.intersection(row.get("unless_companions") or []):
            continue
        if product in (row.get("unless_products") or []):
            continue
        if row_id == "webhooks" and product not in {"Silent Post", "Relay Response"} and not webhook_needed:
            continue
        if row_id == "payer_auth" and facts.get("payer_auth_shown"):
            continue
        if row_id == "saved_cards" and facts.get("saved_cards_shown"):
            continue
        if row_id == "receipt_email" and facts.get("receipt_email_shown"):
            continue
        if row_id == "mle_day_one":
            continue
        rows.append(
            {
                "id": row["id"],
                "title": row["title"],
                "capability": names.get(row.get("capability"), row.get("capability")),
                "effort": row.get("effort"),
                "gain": row.get("gain"),
            }
        )
    return rows


def platform_lines(platforms: list[dict[str, Any]]) -> list[str]:
    catalog = load_move_catalog().get("platforms") or {}
    if not platforms:
        return ["- No e-commerce or accounting platform shown. Treat this as custom code."]
    lines = [str(catalog.get("rule") or "")]
    for item in platforms:
        signals = ", ".join(f"`{s}`" for s in item["platform_signals"])
        lines.append(f"- {item['name']}: platform signals {signals}.")
        if item["anet_module_shown"]:
            mods = ", ".join(f"`{s}`" for s in item["anet_module_signals"])
            lines.append(f"  Authorize.Net module shown ({mods}). This is a plugin swap.")
            if item.get("module_note"):
                lines.append(f"  {item['module_note']}")
        elif item.get("anet_module_disabled"):
            mods = ", ".join(f"`{s}`" for s in item.get("disabled_module_signals") or [])
            lines.append(
                f"  Authorize.Net module installed but disabled ({mods}). Not an active integration; "
                "no plugin swap. Confirm with the merchant before removing it."
            )
        elif item.get("custom_connector"):
            lines.append(f"  {item.get('custom_connector_note') or 'Custom connector code calls Authorize.Net. This is code, not a plugin swap.'}")
        else:
            lines.append(
                "  The Authorize.Net module itself is not shown. Ask whether payments run through the platform's "
                "Authorize.Net plugin or through custom code."
            )
        if item["status"] == "coming_soon":
            lines.append("  Visa-built VAS SMB connector: coming soon. Tell the merchant it is not available yet.")
        else:
            lines.append(f"  VAS SMB replacement: {item['replacement']} ({item['url']}).")
    lines.append(f"- {catalog.get('signals_note')}")
    return lines


def package_lines(rows: list[dict[str, Any]]) -> list[str]:
    package = load_move_catalog().get("vas_smb_package") or {}
    lines = [str(package.get("rule") or "")]
    if not rows:
        lines.append("- Nothing identified yet to place in the package.")
        return lines
    for row in rows:
        if row["status"] == "in_package":
            lines.append(f"- `{row['item']}` moves to {', '.join(row['capabilities'])}. In the VAS SMB package.")
        elif row["status"] == "confirm_entitlement":
            lines.append(
                f"- `{row['item']}` has no home in the VAS SMB package. Mark it confirm entitlement; do not assume it."
            )
        else:
            lines.append(f"- `{row['item']}` is not in the package map yet. Mark it confirm entitlement.")
    return lines


def enhancement_lines(rows: list[dict[str, Any]]) -> list[str]:
    rule = (load_move_catalog().get("enhancements") or {}).get("rule") or ""
    lines = [rule]
    if not rows:
        lines.append("- None suggested for this inventory.")
        return lines
    for row in rows:
        lines.append(f"- {row['title']}: {row['gain']} Uses {row['capability']}; effort: {row['effort']}.")
    return lines


def notice_lines(product: str, companions: list[dict[str, Any]]) -> list[str]:
    catalog = load_move_catalog()
    lines: list[str] = []
    companion_ids = {str(item.get("id") or "") for item in companions or []}
    if companion_ids.intersection({"CIM", "ARB"}):
        lines.append(f"- Stored card data: {catalog['stored_data_notice']}")
    if product != "unidentified" or companion_ids:
        lines.append(f"- Authorize.Net payments after cutover: {catalog['legacy_refund_notice']}")
    return lines


def move_sections(facts: dict[str, Any], product: str, companions: list[dict[str, Any]]) -> list[str]:
    """Extra inventory sections: platform, package fit, move notices, enhancements."""
    platforms = detect_platforms(platform_blob(facts), list(facts.get("paths") or []))
    lines = ["", "## Platform plugins", ""]
    lines.extend(platform_lines(platforms))
    lines.extend(["", "## VAS SMB package fit", ""])
    lines.extend(package_lines(package_fit(product, companions)))
    notices = notice_lines(product, companions)
    if notices:
        lines.extend(["", "## Move notices", ""])
        lines.extend(notices)
    lines.extend(["", "## Enhancement opportunities (optional)", ""])
    lines.extend(enhancement_lines(suggest_enhancement_rows(product, companions, facts=facts)))
    return lines


CREDENTIAL_NAME = (
    r"(?:transaction[_\s-]?key|trans[_-]?key|tran[_-]?key|api[_-]?login[_-]?id|login[_-]?id|"
    r"shared[_-]?secret|secret[_-]?key|signature[_-]?key|api[_-]?key|p12[_-]?password|"
    r"merchant[_-]?key|private[_-]?key|password|secret)"
)
CREDENTIAL_LITERAL = re.compile(
    rf"(?i){CREDENTIAL_NAME}[a-z0-9_]*[\"']?\s*(?:=>|[:=,])\s*(?:([\"'])([^\"'\s]{{4,}})\1|(<redacted>))"
)
PLACEHOLDER_VALUE = re.compile(r"(?i)^(?:<(?!redacted>).*|\$\{.*|%.*%|x{3,}|\*{3,}|your[_-].*|.*placeholder.*|changeme|replace.*|todo|example.*|none|null|true|false)$")
ANET_HOST = re.compile(r"(?i)(?<![a-z0-9.-])((?:apitest|api|secure|secure2|test|accept|jstest|js)\.authorize\.net)(?![a-z0-9-])")
DOC_SUFFIXES = (".md", ".txt", ".rst")


def scan_support_signals(files: str) -> dict[str, list[str]]:
    """Find hardcoded credential literals and Authorize.Net hosts by file:line. Values are never kept."""
    parsed = _parse_files(files)
    found: dict[str, list[str]] = {"credentials": [], "anet_hosts": []}
    if isinstance(parsed, str):
        return found
    for item in parsed:
        if item.get("refused"):
            continue
        path = str(item.get("path") or "")
        if path.lower().endswith(DOC_SUFFIXES):
            continue
        for number, line in enumerate(str(item.get("excerpt") or "").splitlines(), start=1):
            match = CREDENTIAL_LITERAL.search(line)
            if match:
                value = match.group(2) or match.group(3) or ""
                if value == "<redacted>" or not PLACEHOLDER_VALUE.match(value):
                    found["credentials"].append(f"`{path}:{number}`")
            for host in sorted({h.lower() for h in ANET_HOST.findall(line)}):
                found["anet_hosts"].append(f"`{path}:{number}` ({host})")
    return found


def support_note_lines(files: str, facts: dict[str, Any], companions: list[dict[str, Any]]) -> list[str]:
    signals = scan_support_signals(files)
    companion_ids = {str(item.get("id") or "") for item in companions or []}
    lines = [
        "- Refunds of old payments: a payment taken on Authorize.Net before cutover is refunded or voided on "
        "Authorize.Net (Merchant Interface or the Authorize.Net API `refundTransaction`), never through VAS "
        "`/refunds`. A payment taken on VAS is refunded with `POST /pts/v2/payments/{id}/refunds`.",
        "- Hosts by environment: VAS Sandbox `https://apitest.visaacceptance.com` (portal https://cte.acceptance.visa.com/); "
        "VAS Production `https://api.visaacceptance.com` (portal https://acceptance.visa.com/). "
        "Authorize.Net used `apitest.authorize.net` (sandbox) and `api.authorize.net` (production).",
    ]
    env = str(facts.get("environment") or "").strip()
    if env:
        lines.append(f"- Environment the code shows today: {env}.")
    if signals["credentials"]:
        lines.append(
            "- Hardcoded credentials: the scan saw credential values written in code at "
            + ", ".join(signals["credentials"][:20])
            + ". Values are not shown. Move them to the secret store and rotate them; "
            "Authorize.Net credentials do not carry over to VAS."
        )
    else:
        lines.append("- Hardcoded credentials: none seen in the scanned excerpts.")
    if signals["anet_hosts"]:
        lines.append(
            "- Authorize.Net hosts still in code: "
            + ", ".join(signals["anet_hosts"][:20])
            + ". After cutover, new payments sent there go to the Authorize.Net account, not VAS. "
            "Only a refund/void-only path for old Authorize.Net payments may stay."
        )
    else:
        lines.append("- Authorize.Net hosts still in code: none seen in the scanned excerpts.")
    if companion_ids.intersection({"CIM", "ARB"}):
        lines.append(
            "- Recurring and stored cards: keep existing subscribers on Authorize.Net until the official "
            "PCI-compliant data transfer is done. Never run ARB and VAS Subscriptions for the same customer at "
            "once (double billing). When a subscriber is not charged, check both systems."
        )
    return lines


def _size(product: str, companions: list[dict[str, Any]], platforms: list[dict[str, Any]]) -> str:
    if any(item["anet_module_shown"] for item in platforms):
        return "small (plugin swap)"
    size = SIZE_BY_PRODUCT.get(product, "unknown until the product is identified")
    ids = {str(item.get("id") or "") for item in companions or []}
    if ids.intersection({"CIM", "ARB"}):
        size = "large (stored-card and subscription changes, plus the separate data transfer)"
    return size


class MoveToolHandler:
    def analyze(self, files: str, hint: str = "") -> dict[str, Any] | str:
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        usable = [item for item in parsed if not item.get("refused")]
        if not usable:
            return "No usable excerpts. Secret files are refused. Pass source excerpts."
        facts = _collect_facts(usable)
        product, evidence, missing = _detect_product(facts, hint)
        companions = _detect_companions(facts, hint)
        facts["companions"] = companions
        platforms = detect_platforms(platform_blob(facts), list(facts.get("paths") or []))
        return {
            "facts": facts,
            "product": product,
            "evidence": evidence,
            "missing": missing,
            "companions": companions,
            "platforms": platforms,
            "fit": package_fit(product, companions),
            "enhancements": suggest_enhancement_rows(product, companions, facts=facts),
            "questions": _open_questions(product, facts, {}),
            "refused": [item.get("path") for item in parsed if item.get("refused")],
        }

    def suggest_enhancements(self, files: str = "", product: str = "", companions: str = "") -> str:
        facts: dict[str, Any] = {}
        if files.strip():
            result = self.analyze(files)
            if isinstance(result, str):
                return result
            prod, comps = result["product"], result["companions"]
            facts = result.get("facts") or {}
        else:
            prod = (product or "").strip()
            comps = [{"id": c.strip()} for c in (companions or "").split(",") if c.strip()]
            if not prod and not comps:
                return (
                    "Pass `files` (source excerpts), or `product` and optional `companions` "
                    "(comma-separated, for example CIM,ARB)."
                )
        lines = [
            "# Enhancement opportunities",
            "",
            f"- Current integration: `{prod or 'unidentified'}`",
            "- Companions: " + (", ".join(f"`{c.get('id')}`" for c in comps) or "(none)"),
            "- Optional MLE is required ahead of March 1, 2027 and is not an enhancement.",
            "",
        ]
        lines.extend(enhancement_lines(suggest_enhancement_rows(prod, comps, facts=facts)))
        lines.extend(
            [
                "",
                "Ask the merchant which ones they want now, later, or not at all. "
                "Opted-in items go into the plan as separate steps after the core move.",
            ]
        )
        return "\n".join(lines)

    def write_discovery_report(
        self, files: str, audience: str = "merchant_developer", hint: str = "", target: str = ""
    ) -> str:
        text = self._write_discovery_report(files=files, audience=audience, hint=hint, target=target)
        if not structured_enabled() or not text.startswith("# ANET_DISCOVERY.md"):
            return text
        result = self.analyze(files, hint)
        if isinstance(result, str):
            return text
        fields = summary_fields(
            result["product"], result["facts"], result["companions"], result["questions"], result["refused"]
        )
        fields["audience"] = normalize_audience(audience)
        return maybe_append(text, "report", fields)

    def _write_discovery_report(
        self, files: str, audience: str = "merchant_developer", hint: str = "", target: str = ""
    ) -> str:
        key = normalize_audience(audience)
        audiences = load_move_catalog().get("audiences") or {}
        if not key:
            return (
                f"Unknown audience `{mask_text(audience)}`. Available: " + ", ".join(f"`{a}`" for a in audiences)
            )
        result = self.analyze(files, hint)
        if isinstance(result, str):
            return result
        product = result["product"]
        companions = result["companions"]
        platforms = result["platforms"]
        facts = result["facts"]
        size = _size(product, companions, platforms)
        plugin = any(item["anet_module_shown"] for item in platforms)

        lines = [
            "# ANET_DISCOVERY.md",
            "",
            "Move from Authorize.Net to Visa Acceptance Solutions SMB (VAS SMB).",
            f"Audience: {audiences[key]}",
            "",
        ]
        if target:
            lines.append(f"- Scan target: `{target}`")
        lines.append(f"- Current integration: `{product}`")
        lines.append("- Companions: " + (", ".join(f"`{c.get('id')}`" for c in companions) or "(none)"))
        lines.append("- Platform: " + (", ".join(p["name"] for p in platforms) or "custom code"))
        lines.append(f"- Rough size: {size}")
        lines.append("")

        if key == "merchant_owner":
            lines.extend(["## What changes", ""])
            plain = PLAIN_PRODUCT.get(product, "an Authorize.Net integration we still need to identify")
            lines.append(f"- Today the business takes payments through {plain}.")
            if plugin:
                lines.append("- The move is mostly a plugin swap on your store or accounting platform.")
            for row in result["fit"]:
                if row["status"] == "in_package":
                    lines.append(f"- `{row['item']}` moves to {', '.join(row['capabilities'])} in VAS SMB.")
                else:
                    lines.append(f"- `{row['item']}` needs a check that your VAS SMB account includes it.")
            lines.extend(["", "## Things to plan for", ""])
            lines.extend(notice_lines(product, companions) or ["- Nothing special beyond the switch itself."])
            lines.extend(["", "## What you could gain (optional)", ""])
            for row in result["enhancements"]:
                lines.append(f"- {row['title']}: {row['gain']}")
            return "\n".join(lines)

        if key == "sales_engineer":
            lines.extend(["## Summary", ""])
            lines.append(
                f"- `{product}` with {len(companions)} companion product(s); rough size {size}. "
                "This is a planning estimate, not a quote."
            )
            if plugin:
                lines.append("- Plugin swap: point the merchant to the platform replacement below.")
        else:
            lines.extend(["## Evidence", ""])
            lines.extend(f"- {line}" for line in result["evidence"] or ["(none)"])
            lines.append("")
            lines.append("Files read: " + (", ".join(f"`{p}`" for p in facts.get("paths") or []) or "(none)"))
            if result["refused"]:
                lines.append("Refused secret paths: " + ", ".join(f"`{p}`" for p in result["refused"]))
            if facts.get("redacted"):
                lines.append("Secret-looking values were redacted.")

        lines.extend(["", "## Platform plugins", ""])
        lines.extend(platform_lines(platforms))
        lines.extend(["", "## VAS SMB package fit", ""])
        lines.extend(package_lines(result["fit"]))
        notices = notice_lines(product, companions)
        if notices:
            lines.extend(["", "## Move notices", ""])
            lines.extend(notices)
        lines.extend(["", "## Enhancement opportunities (optional)", ""])
        lines.extend(enhancement_lines(result["enhancements"]))

        if key == "isv_developer":
            lines.extend(["", "## Partner and multi-merchant questions", ""])
            lines.append(
                "- Is this a partner or technology-partner integration? Do not add "
                "`clientReferenceInformation.partner.solutionId` until the code or the user supplies it."
            )
            lines.append("- How many merchant IDs does this integration serve, and how are their credentials stored?")
            lines.append("- Should each merchant move on its own schedule, or all at once?")

        if key == "support":
            lines.extend(["", "## Go-live checks", ""])
            lines.append("- JWT form chosen and keys loaded from the secret store the inventory showed.")
            lines.append("- Sandbox payment, refund, and void tested by the developer before Production.")
            lines.append("- Webhook subscription active and its healthCheckUrl answering, when webhooks are in scope.")
            lines.append("- Authorize.Net refund and void path still reachable for payments taken before cutover.")
            lines.append("- Use `troubleshoot_integration` and `get_response_code_guide` when a symptom appears.")
            lines.extend(["", "## Support notes", ""])
            lines.extend(support_note_lines(files, facts, companions))

        if key in {"merchant_developer", "isv_developer", "support"}:
            lines.extend(["", "## Open questions", ""])
            if result["questions"]:
                lines.extend(grouped_question_lines(result["questions"]))
            else:
                lines.append("- None from this inventory.")

        if key in {"merchant_developer", "isv_developer"}:
            lines.extend(
                [
                    "",
                    "## Next calls",
                    "",
                    "- `inventory_anet_integration` with the same excerpts for full checkout facts",
                    "- Ask the open questions and wait",
                    "- `draft_migration_plan` with the answers",
                    "- `check_replacement` after the client writes the replacement",
                ]
            )
        lines.extend(
            [
                "",
                "Guidance only. This MCP does not send a payment. Save this report as `ANET_DISCOVERY.md` "
                "in the merchant's repository if the developer wants it kept.",
            ]
        )
        return "\n".join(lines)
