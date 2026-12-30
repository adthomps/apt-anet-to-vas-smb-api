"""Inventory, open questions, migration plan, and replacement checks.

The client passes excerpts. This handler does not open a disk path and does
not call the network. Secret-looking values are redacted before they are
printed. Sample placeholders are not merchant answers.
"""

from __future__ import annotations

import re
from typing import Any

from anet_vas_smb_mcp import CHECKOUT_VERSION, INSTALLED_VERSION, __version__
from anet_vas_smb_mcp.domain.common import HTTP_SIGNATURE_KEYS as HTTP_SIGNATURE_KEYS
from anet_vas_smb_mcp.domain.common import JWT_FORMS as JWT_FORMS
from anet_vas_smb_mcp.domain.common import NO_ANSWERS as NO_ANSWERS
from anet_vas_smb_mcp.domain.common import YES_ANSWERS as YES_ANSWERS
from anet_vas_smb_mcp.domain.common import (
    http_signature_refusal as http_signature_refusal,
)
from anet_vas_smb_mcp.domain.common import is_http_signature as is_http_signature
from anet_vas_smb_mcp.domain.detection import AIM_LEGACY as AIM_LEGACY
from anet_vas_smb_mcp.domain.detection import ANET_API_HOST as ANET_API_HOST
from anet_vas_smb_mcp.domain.detection import ANET_DOC_MENTION as ANET_DOC_MENTION
from anet_vas_smb_mcp.domain.detection import CHARGE_TYPES as CHARGE_TYPES
from anet_vas_smb_mcp.domain.detection import CREATE_TRANSACTION as CREATE_TRANSACTION
from anet_vas_smb_mcp.domain.detection import REPORTING_PRODUCT as REPORTING_PRODUCT
from anet_vas_smb_mcp.domain.detection import SDK_MARKERS as SDK_MARKERS
from anet_vas_smb_mcp.domain.detection import _companion_catalog as _companion_catalog
from anet_vas_smb_mcp.domain.detection import _companion_lines as _companion_lines
from anet_vas_smb_mcp.domain.detection import (
    _companion_next_calls as _companion_next_calls,
)
from anet_vas_smb_mcp.domain.detection import _detect_companions as _detect_companions
from anet_vas_smb_mcp.domain.detection import _detect_product as _detect_product
from anet_vas_smb_mcp.domain.detection import _has_form_post as _has_form_post
from anet_vas_smb_mcp.domain.detection import _has_silent_post as _has_silent_post
from anet_vas_smb_mcp.domain.detection import _has_vas_path as _has_vas_path
from anet_vas_smb_mcp.domain.detection import _module_product as _module_product
from anet_vas_smb_mcp.domain.detection import (
    _shown_primary_products as _shown_primary_products,
)
from anet_vas_smb_mcp.domain.detection import _signal_present as _signal_present
from anet_vas_smb_mcp.domain.detection import (
    has_anet_code_signal as has_anet_code_signal,
)
from anet_vas_smb_mcp.domain.detection import mixed_tree_products as mixed_tree_products
from anet_vas_smb_mcp.domain.detection import mixed_tree_reply as mixed_tree_reply
from anet_vas_smb_mcp.domain.facts import _DISABLED_MODULE_LINE as _DISABLED_MODULE_LINE
from anet_vas_smb_mcp.domain.facts import _NEGATION_AFTER as _NEGATION_AFTER
from anet_vas_smb_mcp.domain.facts import _NEGATION_BEFORE as _NEGATION_BEFORE
from anet_vas_smb_mcp.domain.facts import _NOTE_SUFFIXES as _NOTE_SUFFIXES
from anet_vas_smb_mcp.domain.facts import _SALE_TYPE_SDK as _SALE_TYPE_SDK
from anet_vas_smb_mcp.domain.facts import ANET_CODE_SIGNAL as ANET_CODE_SIGNAL
from anet_vas_smb_mcp.domain.facts import CANCEL_URL_CONFIG as CANCEL_URL_CONFIG
from anet_vas_smb_mcp.domain.facts import CARD_INPUT_SIGNALS as CARD_INPUT_SIGNALS
from anet_vas_smb_mcp.domain.facts import DYNAMIC_AMOUNT as DYNAMIC_AMOUNT
from anet_vas_smb_mcp.domain.facts import (
    DYNAMIC_AMOUNT_ANSWERS as DYNAMIC_AMOUNT_ANSWERS,
)
from anet_vas_smb_mcp.domain.facts import FIELD_PATTERNS as FIELD_PATTERNS
from anet_vas_smb_mcp.domain.facts import HTML_AMOUNT_PATTERNS as HTML_AMOUNT_PATTERNS
from anet_vas_smb_mcp.domain.facts import KNOWN_CURRENCIES as KNOWN_CURRENCIES
from anet_vas_smb_mcp.domain.facts import LANGUAGE_QUESTION as LANGUAGE_QUESTION
from anet_vas_smb_mcp.domain.facts import PAGE_SUFFIXES as PAGE_SUFFIXES
from anet_vas_smb_mcp.domain.facts import PARTNER_SIGNALS as PARTNER_SIGNALS
from anet_vas_smb_mcp.domain.facts import RAW_CARD_ON_SERVER as RAW_CARD_ON_SERVER
from anet_vas_smb_mcp.domain.facts import RETURN_URL_CONFIG as RETURN_URL_CONFIG
from anet_vas_smb_mcp.domain.facts import SECRET_STORE_SIGNALS as SECRET_STORE_SIGNALS
from anet_vas_smb_mcp.domain.facts import SERVER_ROUTE as SERVER_ROUTE
from anet_vas_smb_mcp.domain.facts import SERVER_SUFFIXES as SERVER_SUFFIXES
from anet_vas_smb_mcp.domain.facts import VALUE_PATTERNS as VALUE_PATTERNS
from anet_vas_smb_mcp.domain.facts import _amount_answer as _amount_answer
from anet_vas_smb_mcp.domain.facts import _carried_page_url as _carried_page_url
from anet_vas_smb_mcp.domain.facts import _code_detection_blob as _code_detection_blob
from anet_vas_smb_mcp.domain.facts import _collect_facts as _collect_facts
from anet_vas_smb_mcp.domain.facts import _detect_link_shape as _detect_link_shape
from anet_vas_smb_mcp.domain.facts import _detect_partner as _detect_partner
from anet_vas_smb_mcp.domain.facts import _detection_blob as _detection_blob
from anet_vas_smb_mcp.domain.facts import (
    _excerpt_shows_partner as _excerpt_shows_partner,
)
from anet_vas_smb_mcp.domain.facts import (
    _inside_not_present_list as _inside_not_present_list,
)
from anet_vas_smb_mcp.domain.facts import _is_expectation_path as _is_expectation_path
from anet_vas_smb_mcp.domain.facts import _jwt_form_blob as _jwt_form_blob
from anet_vas_smb_mcp.domain.facts import (
    _partner_match_negated as _partner_match_negated,
)
from anet_vas_smb_mcp.domain.facts import _sdk_sale_type as _sdk_sale_type
from anet_vas_smb_mcp.domain.facts import (
    _unique_inventory_language as _unique_inventory_language,
)
from anet_vas_smb_mcp.domain.facts import (
    _without_disabled_modules as _without_disabled_modules,
)
from anet_vas_smb_mcp.domain.facts import _zero_amount as _zero_amount
from anet_vas_smb_mcp.domain.facts import (
    language_unanswered_reply as language_unanswered_reply,
)
from anet_vas_smb_mcp.domain.facts import (
    resolve_coding_language as resolve_coding_language,
)
from anet_vas_smb_mcp.domain.manifest_audit import (
    audit_manifests,
    render_manifest_audit,
)
from anet_vas_smb_mcp.domain.parsing import EXCERPT_LIMIT as EXCERPT_LIMIT
from anet_vas_smb_mcp.domain.parsing import REDACTION as REDACTION
from anet_vas_smb_mcp.domain.parsing import SECRET_ASSIGN as SECRET_ASSIGN
from anet_vas_smb_mcp.domain.parsing import _parse_answers as _parse_answers
from anet_vas_smb_mcp.domain.parsing import _parse_files as _parse_files
from anet_vas_smb_mcp.domain.parsing import _redact as _redact
from anet_vas_smb_mcp.domain.plan import PRODUCT_NAMES as PRODUCT_NAMES
from anet_vas_smb_mcp.domain.plan import (
    SAMPLE_MERCHANT_VALUES as SAMPLE_MERCHANT_VALUES,
)
from anet_vas_smb_mcp.domain.plan import _carried_lines as _carried_lines
from anet_vas_smb_mcp.domain.plan import (
    _confirmed_destination as _confirmed_destination,
)
from anet_vas_smb_mcp.domain.plan import _destination_kind as _destination_kind
from anet_vas_smb_mcp.domain.plan import _locked_destination as _locked_destination
from anet_vas_smb_mcp.domain.plan import _map_concept as _map_concept
from anet_vas_smb_mcp.domain.plan import _normalize_product as _normalize_product
from anet_vas_smb_mcp.domain.plan import _plan_destination as _plan_destination
from anet_vas_smb_mcp.domain.platforms import _mark_plugin_method as _mark_plugin_method
from anet_vas_smb_mcp.domain.platforms import platform_blob as platform_blob
from anet_vas_smb_mcp.domain.questions import CIM_ARB_ACK_KEYS as CIM_ARB_ACK_KEYS
from anet_vas_smb_mcp.domain.questions import SIM_QUESTIONS as SIM_QUESTIONS
from anet_vas_smb_mcp.domain.questions import _checkout_lead as _checkout_lead
from anet_vas_smb_mcp.domain.questions import _constraint_lines as _constraint_lines
from anet_vas_smb_mcp.domain.questions import _open_questions as _open_questions
from anet_vas_smb_mcp.domain.questions import (
    _open_questions_core as _open_questions_core,
)
from anet_vas_smb_mcp.domain.questions import _shape_question as _shape_question
from anet_vas_smb_mcp.domain.questions import (
    cim_arb_ack_answered as cim_arb_ack_answered,
)
from anet_vas_smb_mcp.domain.questions import (
    companions_need_manual_move as companions_need_manual_move,
)
from anet_vas_smb_mcp.domain.questions import (
    grouped_question_lines as grouped_question_lines,
)
from anet_vas_smb_mcp.domain.questions import partner_decision as partner_decision
from anet_vas_smb_mcp.domain.questions import question_groups as question_groups
from anet_vas_smb_mcp.domain.questions import (
    replacement_constraint_lines as replacement_constraint_lines,
)
from anet_vas_smb_mcp.domain.questions import (
    secret_store_decision as secret_store_decision,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _HTTP_SIGNATURE_ARTIFACT_RE as _HTTP_SIGNATURE_ARTIFACT_RE,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _HTTP_SIGNATURE_NEGATION_RE as _HTTP_SIGNATURE_NEGATION_RE,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _HTTP_SIGNATURE_PHRASE_RE as _HTTP_SIGNATURE_PHRASE_RE,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    ANET_HANDLER_LEFT as ANET_HANDLER_LEFT,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    ANET_NEW_PAYMENT_TYPES as ANET_NEW_PAYMENT_TYPES,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    LEGACY_REFUND_KEYS as LEGACY_REFUND_KEYS,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    WORKSTREAM_REPLACEMENT_TOKENS as WORKSTREAM_REPLACEMENT_TOKENS,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _assumed_merchant_flags as _assumed_merchant_flags,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _copied_anet_solution_flags as _copied_anet_solution_flags,
)
from anet_vas_smb_mcp.domain.replacement_check import _environment as _environment
from anet_vas_smb_mcp.domain.replacement_check import (
    _has_anet_payment_path as _has_anet_payment_path,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _inventory_sale_type as _inventory_sale_type,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _is_legacy_refund_only as _is_legacy_refund_only,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _leftover_http_signature as _leftover_http_signature,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _legacy_refund_answered as _legacy_refund_answered,
)
from anet_vas_smb_mcp.domain.replacement_check import _origin_error as _origin_error
from anet_vas_smb_mcp.domain.replacement_check import (
    _replacement_keeps_sale as _replacement_keeps_sale,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _supplied_values as _supplied_values,
)
from anet_vas_smb_mcp.domain.replacement_check import (
    _workstream_replacement_flags as _workstream_replacement_flags,
)
from anet_vas_smb_mcp.domain.secret_paths import _ENV_VARIANT_RE as _ENV_VARIANT_RE
from anet_vas_smb_mcp.domain.secret_paths import (
    SECRET_CONFIG_SUFFIXES as SECRET_CONFIG_SUFFIXES,
)
from anet_vas_smb_mcp.domain.secret_paths import SECRET_PATH_NAMES as SECRET_PATH_NAMES
from anet_vas_smb_mcp.domain.secret_paths import (
    SECRET_PATH_PREFIXES as SECRET_PATH_PREFIXES,
)
from anet_vas_smb_mcp.domain.secret_paths import (
    SECRET_PATH_SUFFIXES as SECRET_PATH_SUFFIXES,
)
from anet_vas_smb_mcp.domain.secret_paths import (
    is_secret_path_name as is_secret_path_name,
)
from anet_vas_smb_mcp.domain.soap_signals import REPORTING_CALLS as REPORTING_CALLS
from anet_vas_smb_mcp.domain.soap_signals import SOAP_CHARGE as SOAP_CHARGE
from anet_vas_smb_mcp.domain.soap_signals import SOAP_ENDPOINT as SOAP_ENDPOINT
from anet_vas_smb_mcp.prompts import errors
from anet_vas_smb_mcp.prompts.security import LOGGING_RULE
from anet_vas_smb_mcp.services.session_store import remember_scan
from anet_vas_smb_mcp.tools.move_tools import move_sections
from anet_vas_smb_mcp.tools.ops_deliverables import pci_transfer_packet, pointer_handoff
from anet_vas_smb_mcp.utils.catalog import load_api_catalog
from anet_vas_smb_mcp.utils.constants import PortalUrls
from anet_vas_smb_mcp.utils.destination import (
    conflict_reply,
    destination_conflict,
    destination_id,
    destination_lines,
    is_hosted_uc_product,
)
from anet_vas_smb_mcp.utils.multitenant import SOLUTION_ID_NOTE, multi_tenant_plan_lines
from anet_vas_smb_mcp.utils.questionnaire import (
    claim_conflict,
    claim_conflict_reply,
    claim_lines,
    effective_product,
    saved_cards_claimed,
)
from anet_vas_smb_mcp.utils.ready_answers import (
    jwt_claim_flags,
    jwt_teaching_lines,
    mle_lock_flags,
    normalize_answer_set,
    normalize_client_version,
    normalize_origin,
    normalize_page_url,
    normalize_payment_types,
    origin_flags,
    ready_bit,
    ready_lines,
)
from anet_vas_smb_mcp.utils.scan import format_locations
from anet_vas_smb_mcp.utils.skill_gates import (
    AUTH_PARAGRAPH,
    GATHER_TO_CHECK_TOOLS,
    identity_gate_lines,
    start_refusal,
)
from anet_vas_smb_mcp.utils.structured import (
    maybe_append,
    remember_structured,
    summary_fields,
)
from anet_vas_smb_mcp.utils.untrusted import UNTRUSTED_SCAN_BANNER, quote_untrusted
from anet_vas_smb_mcp.utils.workstreams import (
    DATA_TRANSFER,
    detect_workstreams,
    files_lines,
    plugin_reads_gateway_name,
    workstream_sections,
)


class InventoryToolHandler:
    def get_guidance_identity(self) -> str:
        catalog = load_api_catalog()
        docs = catalog.get("docs") or {}
        stamp = catalog.get("source_stamp") or {}
        authorize_net = str(stamp.get("authorize_net") or docs.get("authorize_net") or "https://developer.authorize.net")
        vas = str(stamp.get("vas") or docs.get("vas") or "https://docs.visaacceptance.com/vas/experience/")
        vas_smb = str(stamp.get("vas_smb") or docs.get("vas_smb") or "https://docs.visaacceptance.com/smb/experience/")
        confirmed_on = str(stamp.get("confirmed_on") or "")
        auth = AUTH_PARAGRAPH
        refusal = start_refusal(auth)
        if refusal:
            return refusal
        required = ", ".join(f"`{name}`" for name in GATHER_TO_CHECK_TOOLS if name != "get_guidance_identity")
        lines = [
            "# Guidance identity",
            "",
            f"- Package version: `{__version__}`",
            *(
                [
                    (
                        f"- Installed metadata version `{INSTALLED_VERSION}` disagrees with "
                        f"this checkout `{CHECKOUT_VERSION}`. Reload the checkout server. "
                        "Do not start from the stale stamp."
                    )
                ]
                if INSTALLED_VERSION and CHECKOUT_VERSION and INSTALLED_VERSION != CHECKOUT_VERSION
                else []
            ),
            "- Version alone is not enough. Quote the auth paragraph below.",
            f"- Auth paragraph: {auth}",
            "- Call the environments Production and Sandbox. Do not lead with CAS.",
            f"- Required tools: {required}. "
            "`gather_anet_excerpts` may accept a local path or public GitHub URL "
            "and then feeds the same excerpt inventory path.",
            f"- Source stamp: official hubs confirmed on `{confirmed_on}`.",
            f"- Authorize.Net hub: {authorize_net}",
            f"- VAS hub: {vas}",
            f"- VAS SMB hub: {vas_smb}",
            "- Compass stays a naming aid. Official hubs are the identity source for Authorize.Net and VAS methods.",
            "- If the quoted auth paragraph is not JWT only, "
            "or it uses the retired sandbox deadline wording, stop and reload `anet-vas-smb-mcp`. Do not continue into a replacement.",
            "- Leave one `anet-vas-smb-mcp` server connected. A stale user-level server can answer while this checkout is current.",
            "- Refuse to start a migration when gather-to-check tools are missing or the auth paragraph is stale.",
            "- Network: this MCP makes no authenticated VAS call. "
            "`gather_anet_excerpts` and `write_discovery_report` may fetch a public GitHub URL, "
            "or a private repo when `ANET_VAS_SMB_GITHUB_TOKEN` is set. "
            "The developer proves Sandbox JWT keys with their own code, the official REST Client SDK, "
            "or `scripts/verify_sandbox_credentials.py --confirm yes`. "
            "This MCP never sends a payment and never calls Production.",
        ]
        lines.extend(identity_gate_lines(auth))
        lines.append("- Next tool: `gather_anet_excerpts` or `inventory_anet_integration`.")
        return "\n".join(lines)

    def inventory_anet_integration(
        self,
        files: str,
        hint: str = "",
        answers: str = "",
        record_scan: bool = True,
        scan_id: str = "",
    ) -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        refused = [item for item in parsed if item.get("refused")]
        usable = [item for item in parsed if not item.get("refused")]
        if refused and not usable:
            return maybe_append(
                "# Inventory refused\n\n"
                "The MCP does not read secret files. Pass source excerpts. "
                "Do not pass `.dev.vars`, `.env`, or `.p12` paths.\n\n"
                + "\n".join(f"- {quote_untrusted(item.get('path'))}" for item in refused),
                "inventory",
                summary_fields("unidentified", {}, [], [], [str(item.get("path")) for item in refused]),
            )
        facts = _collect_facts(usable)
        _mark_plugin_method(facts)
        mixed = mixed_tree_products(facts)
        if mixed:
            return maybe_append(
                mixed_tree_reply(mixed, facts),
                "inventory",
                summary_fields("unidentified", facts, [], [], []),
            )
        product, evidence, missing = _detect_product(facts, hint)
        companions = _detect_companions(facts, hint)
        facts["companions"] = companions
        answer_map = _parse_answers(answers) if answers.strip() else {}
        if isinstance(answer_map, str):
            return answer_map
        code_product = product
        facts["code_product"] = code_product
        claimed_conflict = claim_conflict(code_product, answer_map)
        if claimed_conflict:
            return claim_conflict_reply(code_product, claimed_conflict)
        walk, product_source = effective_product(code_product, answer_map)
        if product_source == "claim":
            evidence = list(evidence) + [
                f"User claim names `{walk}`. This is a user claim, not a code signal."
            ]
        dest_product = walk if product_source == "claim" else code_product
        conflict = (
            destination_conflict(dest_product, facts, answer_map)
            if dest_product not in {"unidentified", ""}
            else []
        )
        if conflict:
            return conflict_reply(dest_product, conflict, facts, answer_map)
        questions = _open_questions(dest_product, facts, answer_map)
        product = dest_product if dest_product not in {"unidentified", ""} else code_product
        lines = [
            "# Authorize.Net inventory",
            "",
            UNTRUSTED_SCAN_BANNER,
            "",
            "The client passed excerpts. This tool did not open a folder and did not call the network.",
            "Demo material stays outside the catalog. Excerpts may come from a demo folder the user supplies. "
            "The catalog holds products and methods. It does not absorb demo setup, demo secrets, or demo sample values. "
            "No folder named ANET Demos is assumed.",
            "",
            f"- Detected product: {quote_untrusted(product)}",
        ]
        lines.extend(destination_lines(dest_product, facts, answer_map))
        lines.extend(claim_lines(code_product, answer_map))
        lines.append("")
        if hint.strip():
            lines.append(f"- Client hint: {quote_untrusted(hint)}")
        if refused:
            lines.append("- Refused secret paths: " + ", ".join(quote_untrusted(item.get("path")) for item in refused))
        if facts.get("truncated"):
            lines.append("- One or more excerpts were truncated.")
        if facts.get("redacted"):
            lines.append("- Secret-looking values were redacted and are not printed.")
        audit_text = render_manifest_audit(audit_manifests(usable))
        if audit_text:
            lines.extend(["", audit_text.rstrip(), ""])
        lines.extend(["", "## Evidence", ""])
        for line in evidence:
            lines.append(f"- {line}")
        if missing:
            lines.extend(["", "## Missing signals", ""])
            for line in missing:
                lines.append(f"- {line}")
        lines.extend(["", "## Checkout facts", ""])
        if facts.get("amount"):
            lines.append(f"- amount: {quote_untrusted(facts.get('amount'))}")
        elif facts.get("amount_mode") == "dynamic":
            where = format_locations(list(facts.get("amount_locations") or []), limit=2)
            lines.append(f"- amount: dynamic, computed by the code{(' at ' + where) if where else ''}")
        else:
            lines.append("- amount: (not shown)")
        for key in (
            "currency",
            "currency_source",
            "country",
            "country_source",
            "x_type",
            "x_method",
            "relay",
            "language",
            "environment",
            "jwt_form",
        ):
            value = facts.get(key)
            lines.append(f"- {key}: {quote_untrusted(value) if value else '(not shown)'}")
        lines.append(f"- billing/AVS: {'shown' if facts.get('billing_shown') else '(not shown)'}")
        lines.append(
            f"- email: {quote_untrusted(facts.get('email')) if facts.get('email') else ('shown' if facts.get('email_shown') else '(not shown)')}"
        )
        lines.append(f"- CVV: {'shown' if facts.get('cvv_shown') else '(not shown)'}")
        lines.append(f"- card inputs: {'shown' if facts.get('card_inputs') else '(not shown)'}")
        lines.append(f"- locale: {quote_untrusted(facts.get('locale')) if facts.get('locale') else '(not shown)'}")
        lines.append(f"- origin: {quote_untrusted(facts.get('origin')) if facts.get('origin') else '(not shown)'}")
        lines.append(
            f"- receipt/return URL: {quote_untrusted(facts.get('receipt_url')) if facts.get('receipt_url') else '(not shown)'}"
        )
        lines.append(f"- cancel URL: {quote_untrusted(facts.get('cancel_url')) if facts.get('cancel_url') else '(not shown)'}")
        if facts.get("browser_language"):
            lines.append(f"- browser language: {facts.get('browser_language')} (server language above)")
        routes = facts.get("server_routes") or []
        if routes:
            lines.append(f"- server routes: {format_locations(routes, limit=6)}")
        lines.append("")
        lines.append("Present fields: " + (", ".join(facts.get("fields_present") or []) or "(none)"))
        lines.append("Absent from the form: " + (", ".join(facts.get("fields_absent") or []) or "(none listed)"))
        if product in {"SIM", "SIM and DPM"}:
            lines.append(
                "Receipt, cancel, and email-receipt settings absent from the form may still exist "
                "in the Merchant Interface. This source cannot prove they are off."
            )
        if not facts.get("scan_complete"):
            lines.append(
                "Scan incomplete: excerpts do not include the page, the server route, and the payment fields. "
                "An earlier notes file is not a source."
            )
        lines.extend(["", "## Secret store", ""])
        stores = facts.get("secret_stores") or []
        if stores:
            lines.append("- Inventory showed: " + ", ".join(quote_untrusted(name) for name in stores))
            lines.append("- Place `VAS_SMB_*` names in that store. Do not write a new secret-file layout.")
        else:
            lines.append("- (not shown)")
            lines.append(
                "- Ask where this merchant stores secrets. Do not write a new secret-file layout. "
                "Do not copy `.env.example` to `.env` unless that is the store the inventory showed."
            )
        lines.extend(["", "## Partner integration", ""])
        if facts.get("partner_shown"):
            lines.append("- The excerpts show a partner or technology-partner integration.")
            lines.append("- `clientReferenceInformation.partner.solutionId` stays a placeholder until the code or the user supplies the value.")
        else:
            lines.append("- The excerpts do not show a partner or technology-partner integration.")
            lines.append(
                "- Ask whether this is a partner integration before requiring "
                "`clientReferenceInformation.partner.solutionId`. OAuth stays out."
            )
        lines.extend(["", "## Multi-tenant", ""])
        if facts.get("multi_tenant"):
            lines.append("- multi_tenant: yes. Authorize.Net credentials are held per tenant (merchant, account, or shop).")
            lines.append(f"- Signals: {format_locations(list(facts.get('multi_tenant_locations') or []))}")
            lines.append(
                "- Each tenant moves on its own with its own VAS SMB JWT credentials (`partner_onboarding` workstream). "
                "Amount, currency, and country are per transaction."
            )
        else:
            lines.append("- multi_tenant: no per-tenant Authorize.Net credentials shown.")
        if facts.get("anet_solution_id_locations"):
            lines.append(f"- {SOLUTION_ID_NOTE}")
        lines.extend(["", "## Logging", "", f"- {LOGGING_RULE}"])
        lines.extend(["", "## Detected companions", ""])
        lines.extend(_companion_lines(companions, product, hint))
        lines.extend(["", "## Hosts found", ""])
        hosts = facts.get("hosts") or []
        if hosts:
            for host in hosts:
                lines.append(f"- {quote_untrusted(host)}")
        else:
            lines.append("- (none shown)")
        lines.extend(move_sections(facts, dest_product, companions))
        lines.extend(["", "## Open questions", ""])
        if questions:
            lines.extend(grouped_question_lines(questions))
        else:
            lines.append("- No open merchant questions from this inventory.")
        mapped = _map_concept(dest_product if dest_product not in {"unidentified", ""} else "")
        dest_now = destination_id(dest_product, facts, answers=answer_map)
        next_calls = [
            "",
            "## Next calls",
            "",
            "- `get_guidance_identity`",
        ]
        if mapped:
            next_calls.append(f"- `map_anet_concept` with `{mapped}` and the same excerpts")
            next_calls.append(f"- `get_field_map` with `{mapped}` and the same excerpts")
        else:
            next_calls.append(
                "- Product is not identified. Do not next-call a hosted mapping from an unnamed product."
            )
            if any(str(item.get("id") or "").startswith("q_") for item in questions):
                next_calls.append("- Ask the questionnaire. Wait. Those answers are user claims, not code signals.")
            elif not dest_now:
                next_calls.append(
                    "- Gather found no Authorize.Net code signal. Ask whether the user still wants a move assessment "
                    "before asking the questionnaire."
                )
        next_calls.extend(
            [
                *_companion_next_calls(companions),
            ]
        )
        if dest_now:
            next_calls.append("- `get_catalog_endpoint` for the destination path this inventory named")
        else:
            next_calls.append("- Do not look up a Unified Checkout, Flex, Pay by Link, or Payments catalog path while destination is none.")
        next_calls.extend(
            [
                "- Ask the open questions. Do not fill them with a sample, a usual option, or silence.",
                "- `draft_move_plan` with the same excerpts, or with `scan_id`, and the user answers",
            ]
        )
        lines.extend(next_calls)
        files_json = files if isinstance(files, str) else ""
        scan_facts = {"product": product, "language": facts.get("language")}
        if record_scan:
            scan_id = remember_scan(
                files_json=files_json,
                facts=scan_facts,
                target="",
                mode="inventory",
                refused=[str(item.get("path") or "") for item in refused],
            )
        elif scan_id:
            from anet_vas_smb_mcp.services.session_store import update_scan_facts

            update_scan_facts(scan_id, scan_facts)
        if scan_id:
            lines.append(f"- scan_id: `{scan_id}`")
        fields = summary_fields(
            product,
            facts,
            companions,
            questions,
            [str(item.get("path")) for item in refused],
            answers=answer_map,
        )
        fields["scan_id"] = scan_id
        return maybe_append("\n".join(lines), "inventory", fields)

    def draft_migration_plan(
        self,
        files: str = "",
        environment: str = "",
        jwt_form: str = "",
        language: str = "",
        path_mode: str = "modify_existing",
        answers: str = "",
        destination: str = "",
    ) -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        if is_http_signature(jwt_form) or is_http_signature(destination):
            return http_signature_refusal()
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        if jwt_form.strip():
            answer_map.setdefault("jwt_form", jwt_form.strip())
        if environment.strip():
            answer_map.setdefault("environment", environment.strip())
        if language.strip():
            answer_map.setdefault("language", language.strip())
        if destination.strip() and files.strip():
            answer_map.setdefault("destination", destination.strip())
        chosen_form = str(answer_map.get("jwt_form") or "")
        if chosen_form and is_http_signature(chosen_form):
            return http_signature_refusal()
        if chosen_form and chosen_form.strip().lower() not in JWT_FORMS and chosen_form.strip().lower() not in {
            "jwt",
            "overview",
        }:
            return errors.unknown_topic(chosen_form, ["p12", "shared_secret", "rest_sdk"])
        if chosen_form.strip().lower() in {"jwt", "overview"}:
            answer_map.pop("jwt_form", None)

        facts: dict[str, Any] = {"code_product": "unidentified"}
        product = "unidentified"
        evidence: list[str] = []
        walk = product
        product_source = "unidentified"
        if files.strip():
            parsed = _parse_files(files)
            if isinstance(parsed, str):
                return parsed
            usable = [item for item in parsed if not item.get("refused")]
            if not usable:
                return self.inventory_anet_integration(files)
            facts = _collect_facts(usable)
            _mark_plugin_method(facts)
            mixed = mixed_tree_products(facts)
            if mixed:
                return mixed_tree_reply(mixed, facts)
            product, evidence, _missing = _detect_product(facts, "")
            facts["companions"] = _detect_companions(facts, "")
            facts["code_product"] = product
            claimed_conflict = claim_conflict(product, answer_map)
            if claimed_conflict:
                return claim_conflict_reply(product, claimed_conflict)
            walk, product_source = effective_product(product, answer_map)
            if product_source == "claim":
                evidence = list(evidence) + [
                    f"User claim names `{walk}`. This is a user claim, not a code signal."
                ]
        else:
            facts["companions"] = []
            walk, product_source = effective_product(product, answer_map)
            if product_source == "claim":
                evidence = [f"User claim names `{walk}`. This is a user claim, not a code signal."]
        dest_product = walk if product_source == "claim" else product
        shown_form = str(facts.get("jwt_form") or "").strip().lower()
        if shown_form and "jwt_form" not in answer_map:
            answer_map["jwt_form"] = shown_form
        conflict = (
            destination_conflict(dest_product, facts, answer_map)
            if files.strip() and dest_product not in {"unidentified", ""}
            else []
        )
        if conflict:
            return conflict_reply(dest_product, conflict, facts, answer_map)
        questions = _open_questions(dest_product, facts, answer_map)
        locked = _locked_destination(dest_product, facts, answer_map)
        confirmed = _plan_destination(answer_map.get("destination"), locked, dest_product, facts, answer_map)
        env_label, host = _environment(answer_map.get("environment") or facts.get("environment"))
        form_key = str(answer_map.get("jwt_form") or "").strip().lower()
        form_label = JWT_FORMS.get(form_key, "")
        origin = str(answer_map.get("origin") or "")
        origin_blocks_ready = False
        if origin:
            origin_status, _origin_stored = normalize_origin(origin)
            origin_blocks_ready = origin_status == "invalid" or bool(_origin_error(origin))
        ready = ready_bit(dest_product, facts, answer_map, questions) and not origin_blocks_ready
        lines = [
            "# Move build plan",
            "",
            f"- Identified product: `{dest_product}`",
            f"- Path mode: `{path_mode or 'modify_existing'}`",
            f"- Replacement ready: `{'yes' if ready and confirmed else 'no'}`",
            "- Guidance only. This MCP does not send a payment.",
            "- There is no dual run.",
            "- Authentication is JWT only.",
            "",
            "## Evidence",
            "",
        ]
        if evidence:
            for line in evidence:
                lines.append(f"- {line}")
        elif facts.get("paths"):
            lines.append("- Excerpts were passed. The payment product is not identified from those excerpts.")
            for path in list(facts.get("paths") or [])[:8]:
                lines.append(f"- `{path}`")
        else:
            lines.append("- No excerpts were passed. Inventory the source first.")
        companions = facts.get("companions") or []
        lines.extend(["", "## Detected companions", ""])
        lines.extend(_companion_lines(companions, product, ""))
        lines.extend(["", "## Destination", ""])
        lines.extend(destination_lines(dest_product, facts, answer_map))
        lines.extend(claim_lines(product, answer_map))
        lines.append(f"- Locked fit from the current rule: {locked}")
        if confirmed:
            lines.append(f"- Destination used: {confirmed}")
        else:
            lines.append("- Destination used: unidentified. Do not invent a destination.")
        if destination_id(dest_product, facts, answers=answer_map) == "unified_checkout":
            lines.append("- Flex is not the choice while Unified Checkout can do the job shown in the code.")
        elif destination_id(dest_product, facts, answers=answer_map) == "flex":
            lines.append("- Flex is used only because Unified Checkout cannot do the job shown in the code.")
        workstreams = detect_workstreams(dest_product, facts, companions, answer_map) if facts else []
        ws_ids = [row["id"] for row in workstreams]
        lines.extend(["", "## Carried from the code", ""])
        lines.extend(_carried_lines(facts, answer_map))
        lines.extend(["", "## Answers in this plan", ""])
        answer_state = normalize_answer_set(answer_map)
        stored = answer_state["stored"]
        if answer_map:
            for key in sorted(answer_map):
                if key in answer_state["invalid"]:
                    lines.append(f"- {key}: unnormalized `{answer_map[key]}`")
                    continue
                value = stored.get(key, answer_map[key])
                if key == "environment":
                    label, _host = _environment(value)
                    if label:
                        value = label
                lines.append(f"- {key}: {value}")
        else:
            lines.append("- No user answers yet.")
        lines.extend(ready_lines(answer_map, facts))
        lines.extend(["", "## Session and auth", ""])
        if "plugin_swap" in ws_ids:
            lines.append(
                "- Plugin swap: the replacement plugin creates sessions and signs requests. The lines below apply only "
                "to custom code beside the platform."
            )
        if env_label and host:
            lines.append(f"- Environment: {env_label}")
            lines.append(f"- VAS host: `{host}`")
        else:
            lines.append("- Environment: unanswered. Do not assume Sandbox.")
        dest = destination_id(dest_product, facts, answers=answer_map)
        if dest == "unified_checkout":
            lines.append("- Session call: `POST /uc/v1/sessions` when the locked destination is Unified Checkout.")
            lines.append(
                "- Required session fields: allowedPaymentTypes, country, locale, "
                "amount, currency, and https targetOrigins. Omit clientVersion by default. "
                "An optional pin is MAJOR or MAJOR.MINOR only."
            )
        elif dest == "rest_api":
            lines.append("- Payment call: `POST /pts/v2/payments`. Destination id `rest_api`.")
        elif dest == "pay_by_link":
            lines.append("- Destination id `pay_by_link`. Pay by Link. Do not ask the merchant to confirm this locked fit.")
        elif dest == "flex":
            lines.append("- Flex is used only because Unified Checkout cannot do the job shown in the code.")
            lines.append("- Session call: `POST /microform/v2/sessions`.")
        elif dest == "webhooks":
            lines.append("- Destination id `webhooks`.")
        elif dest == "tms":
            lines.append("- Destination id `tms`. TMS REST manage. No checkout session and no payment call.")
        elif dest == "reporting":
            lines.append("- Destination id `reporting`. Reporting REST. Payments REST is not the destination.")
            lines.append("- Map each shown reporting method to the related VAS reporting REST call.")
        elif dest == "subscriptions":
            lines.append("- Destination id `subscriptions`. Subscriptions REST. No charge product from ARB-only code.")
            lines.append("- Paths: `POST /rbs/v1/plans` and `POST /rbs/v1/subscriptions`.")
        else:
            lines.append("- Destination is unidentified. Do not invent a Unified Checkout session.")
        lines.extend(jwt_teaching_lines())
        if dest == "tms":
            lines.append("- Sign the TMS request with JWT.")
        elif dest == "reporting":
            lines.append("- Sign the reporting request with JWT.")
        elif dest == "subscriptions":
            lines.append("- Sign the Subscriptions request with JWT.")
        elif dest == "rest_api":
            lines.append("- Sign the payment request with JWT.")
        else:
            lines.append("- Sign the session request with JWT.")
        if dest == "flex":
            lines.append("- Browser loads Flex Microform fields from the session.")
            lines.append("- Session response field source: Flex Microform Get Started page.")
        elif dest == "unified_checkout":
            lines.append("- Browser loads clientLibrary and clientLibraryIntegrity from the session.")
            lines.append("- Session response field source: Unified Checkout Get Started page.")
        if form_label:
            lines.append(f"- JWT form: {form_label}")
            if form_key in {"rest_sdk", "sdk", "rest client sdk"}:
                lines.append("- REST Client SDK setup: call `get_auth_guidance` with mode=`rest_sdk`.")
                lines.append("- This plan does not fill SDK config from a sample.")
                lines.append(
                    "- Official SDK index: https://developer.visaacceptance.com/resources/rest-api-sdks.html"
                )
                lines.append(
                    "- SDK setup tutorial: https://docs.visaacceptance.com/experience/merchant/get-started/rest-sdk/sdk-integration/"
                )
                lines.append(
                    "- Install intro: https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/rest-getting-started/restgs-sdk-intro/restgs-sdk-install-intro.html"
                )
                lines.append(
                    "- Do not download SDKs from this MCP. Point the merchant tree at the official language SDK after language is answered."
                )
        else:
            lines.append("- JWT form: unanswered. Do not choose P12, shared secret, or REST Client SDK.")
            lines.append("- Coding tools must ask and wait for `jwt_form` before a coding sketch.")
        lines.append("- MLE shapes: encryptedRequest and encryptedResponse. RSA is RSA-OAEP-256. Do not copy crypto samples.")
        if origin:
            origin_status, origin_stored = normalize_origin(origin)
            origin_error = _origin_error(origin)
            if origin_status == "invalid" or origin_error:
                lines.append(
                    f"- Origin check: {origin_error or 'Stop. A package-registry or other non-page host is not a Unified Checkout origin.'}"
                )
            else:
                lines.append(f"- Origin: `{origin_stored or origin}`")
        lines.extend(workstream_sections(workstreams, questions, facts, dest=dest))
        lines.extend(multi_tenant_plan_lines(facts))
        lines.extend(["", "## Files", ""])
        if "plugin_swap" in ws_ids:
            # The replacement plugin carries checkout, saved cards, 3DS, and wallets; only custom code changes.
            code_change = any(ws in {"checkout", "server_charge", "webhooks", "reporting", "partner_onboarding"} for ws in ws_ids)
            code_change = code_change or any(plugin_reads_gateway_name(row) for row in workstreams)
        else:
            code_change = any(ws not in {"virtual_terminal", "anet_refund_only"} for ws in ws_ids) or not ws_ids
        if "plugin_swap" in ws_ids and not code_change:
            lines.append("- Plugin swap: no code files change. Configure the replacement plugin; keep the old plugin for refunds only.")
        elif confirmed and "unified checkout" in confirmed.lower():
            lines.append("- Add a server route that creates the Unified Checkout session.")
            lines.append("- Change the page so it stops the Authorize.Net form post and mounts Unified Checkout.")
            lines.append("- Add a return route, a receipt route, and a cancel route. Confirm the payment on the server.")
            lines.append("- Coding start: `uc_session`, then `uc_browser`. Do not start from `basic_payment`.")
        elif confirmed and "flex" in confirmed.lower() and "unified checkout" not in confirmed.lower():
            lines.append("- Unified Checkout cannot do the job shown in the code. Use the Flex fallback named in the lock.")
        elif not ws_ids:
            lines.append("- File list waits for a locked destination and the other answers.")
        scanned = files_lines(workstreams, facts)
        if scanned:
            lines.append("- Scanned files to change, by workstream (path and line of each signal):")
            lines.extend("  " + line for line in scanned)
        elif ws_ids:
            lines.append("- The excerpts show no line-level signal to change.")
        lines.extend(["", "## Sandbox checks", ""])
        lines.append("- Each workstream above lists its own Sandbox checks.")
        dest_now = destination_id(dest_product, facts, answers=answer_map)
        if dest_now == "tms":
            lines.append("- TMS customer and customer-scoped payment instrument manage calls succeed on Sandbox.")
            lines.append("- No charge is required. Do not add a payment unless a payment product is also shown.")
        else:
            if "checkout" in ws_ids or is_hosted_uc_product(dest_product):
                lines.append("- Session created. Checkout mounted.")
            lines.append("- Approval and decline judged with the response-code guide. Decline status is DECLINED.")
            lines.append("- Keep session failure, cancel, DECLINED, INVALID_REQUEST, and held review separate.")
        lines.append(f"- Results visible at `{PortalUrls.SANDBOX}` for Sandbox.")
        if str(answer_map.get("fulfillment_needs_webhook") or "").lower() in {"webhook", "yes"}:
            lines.append("- Webhook product id `unifiedCheckout` and event `uc.orders.transactionresults`.")
        lines.extend(["", "## Open questions", ""])
        if questions:
            start, later = question_groups(questions)
            lines.extend(["### Needed to start", ""])
            for question in start or []:
                kind = "required" if question.get("required") else "optional"
                lines.append(f"- `{question['id']}` ({kind}): {question['question']}")
            if not start:
                lines.append("- None. The Sandbox build can start.")
            lines.extend(["", "### Needed before go-live", ""])
            for question in later:
                kind = "required" if question.get("required") else "optional"
                lines.append(f"- `{question['id']}` ({kind}): {question['question']}")
            if not later:
                lines.append("- None.")
            lines.append("")
            lines.append("The replacement is not complete while an open question that changes the build is unanswered.")
        else:
            lines.append("- No open questions.")
        lines.extend(["", "## Out of scope", ""])
        if companions_need_manual_move(companions):
            lines.append(
                f"- Moving stored CIM profiles or ARB subscriptions by code. They need the {DATA_TRANSFER}; "
                "the code and system changes for TMS and Subscriptions are in scope."
            )
        lines.append("- Production keys")
        lines.append("- Any payment sent by this MCP")
        packet = pci_transfer_packet(companions)
        if packet:
            lines.extend(["", packet.rstrip(), ""])
        handoff = pointer_handoff(dest_product)
        if handoff:
            lines.extend(["", handoff.rstrip(), ""])
        plan_fields = summary_fields(product, facts, companions, questions, answers=answer_map)
        dest_now = destination_id(dest_product, facts, answers=answer_map)
        if dest_now:
            plan_fields["destination_id"] = dest_now
        plan_fields["workstreams"] = ws_ids
        plan_fields["replacement_ready"] = bool(ready and confirmed)
        if ready and confirmed:
            lines.append("- Next tool: `get_code_template`.")
            plan_fields["next_tool"] = "get_code_template"
        else:
            lines.append("- Next tool: answer the open questions, then call `draft_move_plan` again.")
            plan_fields["next_tool"] = "draft_move_plan"
        return maybe_append("\n".join(lines), "plan", plan_fields)

    def check_replacement(
        self,
        files: str,
        answers: str = "",
        product: str = "",
        source_files: str = "",
        destination: str = "",
    ) -> str:
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        if is_http_signature(destination) or is_http_signature(str(answer_map.get("destination") or "")):
            return http_signature_refusal()
        if is_http_signature(str(answer_map.get("jwt_form") or "")):
            return http_signature_refusal()
        if destination.strip():
            answer_map.setdefault("destination", destination.strip())
        if product.strip():
            answer_map.setdefault("product", product.strip())

        source_facts: dict[str, Any] = {}
        companions: list[dict[str, Any]] = []
        inventoried = ""
        missing_source = not source_files.strip()
        detected = ""
        if source_files.strip():
            source_parsed = _parse_files(source_files)
            if isinstance(source_parsed, str):
                return source_parsed
            source_usable = [item for item in source_parsed if not item.get("refused")]
            if source_usable:
                source_facts = _collect_facts(source_usable)
                mixed = mixed_tree_products(source_facts)
                if mixed:
                    return mixed_tree_reply(mixed, source_facts)
                detected, _evidence, _missing = _detect_product(source_facts, "")
                companions = _detect_companions(source_facts, "")
                source_facts["companions"] = companions
                source_facts["code_product"] = detected
                claimed_conflict = claim_conflict(detected, answer_map)
                if claimed_conflict:
                    return claim_conflict_reply(detected, claimed_conflict)
                argued = _normalize_product(product)
                if argued and detected in {
                    "SIM",
                    "DPM",
                    "SIM and DPM",
                    "Accept Hosted",
                    "Accept.js",
                    "AIM",
                    "ANET API",
                    "Simple Checkout",
                    "Silent Post",
                    "Relay Response",
                } and argued != detected and not (detected == "SIM and DPM" and argued in {"SIM", "DPM"}):
                    return claim_conflict_reply(detected, argued)
                walk, product_source = effective_product(detected, answer_map)
                if product_source == "claim":
                    inventoried = walk
                else:
                    inventoried = _normalize_product(detected) or inventoried

        usable = [item for item in parsed if not item.get("refused")]
        blob = "\n".join(str(item.get("excerpt") or "") for item in usable)
        lowered = blob.lower()
        conflict = destination_conflict(inventoried, source_facts, answer_map) if inventoried else []
        if conflict:
            return conflict_reply(inventoried, conflict, source_facts, answer_map)
        locked = _locked_destination(inventoried, source_facts, answer_map) if inventoried else "Unidentified. Do not invent a destination."
        resolved = _plan_destination(answer_map.get("destination"), locked, inventoried, source_facts, answer_map)
        kind = _destination_kind(resolved, inventoried)
        source_blob = str(source_facts.get("blob") or "")
        flags: list[str] = []
        manual_move = companions_need_manual_move(companions)
        if saved_cards_claimed(answer_map) and not manual_move:
            manual_move = ["claimed saved cards or subscriptions"]
        if inventoried == "Accept Customer" and "CIM" not in (manual_move or []):
            manual_move = list(manual_move or []) + ["CIM"]
        if inventoried == "ARB" and "ARB" not in (manual_move or []):
            manual_move = list(manual_move or []) + ["ARB"]
        ack_ok = cim_arb_ack_answered(answer_map)

        if _leftover_http_signature(usable):
            flags.append("Leftover request-signature headers are present. Sign the request with JWT.")
        if "x_fp_sequence" in lowered or "x_fp_timestamp" in lowered:
            flags.append("Authorize.Net SIM fingerprint fields are still present.")
        if re.search(r"v-c-merchant-id\s*[:=]", lowered) and "authorization" not in lowered:
            flags.append("v-c-merchant-id appears as a header. The merchant id is a JWT claim.")
        if _has_form_post(lowered):
            flags.append("Authorize.Net form post or SIM fingerprint is still present.")
        if _has_silent_post(lowered):
            flags.append("Authorize.Net Silent Post is still present.")
        legacy_refund_note = ""
        if _has_vas_path(lowered) and _has_anet_payment_path(lowered):
            if _is_legacy_refund_only(lowered) and _legacy_refund_answered(answer_map):
                legacy_refund_note = (
                    "Authorize.Net refund/void-only path kept for payments taken before cutover "
                    "(`anet_legacy_refund_path` answered). Retire it when the refund window for the "
                    "last Authorize.Net payment closes. This is not a dual run."
                )
            else:
                flags.append(
                    "Remaining Authorize.Net payment path is still beside the VAS path. "
                    "If it only refunds or voids payments taken on Authorize.Net before cutover, "
                    "answer `anet_legacy_refund_path` yes and keep only refundTransaction/voidTransaction there."
                )

        if kind == "uc":
            if "allowedpaymenttypes" not in lowered:
                flags.append("Session field missing: allowedpaymenttypes.")
            version_status, _version = normalize_client_version(
                answer_map.get("client_version") or answer_map.get("clientVersion") or ""
            )
            if version_status == "invalid":
                flags.append(
                    "clientVersion pin must be MAJOR or MAJOR.MINOR. Free-text such as exclude is not a pin. "
                    "Omit is the default."
                )
            if "clientversion" in lowered:
                pin = re.search(r"clientversion[\"']?\s*[:=]\s*[\"']?([^\s,\"']+)", blob, re.I)
                if pin and normalize_client_version(pin.group(1))[0] == "invalid":
                    flags.append(
                        "Replacement clientVersion is not a MAJOR or MAJOR.MINOR pin. Omit the field or pin a version."
                    )
            if "https://" not in lowered:
                flags.append("Session field missing: https://.")
            if "targetorigins" in lowered and "https://" not in lowered:
                flags.append("targetOrigins does not show an https origin.")
            flags.extend(origin_flags(blob, answer_map))
            flags.extend(jwt_claim_flags(blob))
            flags.extend(mle_lock_flags(blob))
            if "encryptedrequest" not in lowered or "encryptedresponse" not in lowered:
                flags.append("MLE shapes missing on the session POST.")
            if "rsa-oaep-256" not in lowered:
                flags.append("RSA-OAEP-256 is not named.")
            receipt = str(answer_map.get("receipt_url") or "")
            cancel = str(answer_map.get("cancel_url") or "")
            if receipt:
                receipt_status, _receipt_stored = normalize_page_url(receipt)
                if receipt_status != "ok":
                    flags.append(
                        "Receipt URL is not ready. Use an https URL with a hostname. "
                        "An http URL does not pass this check."
                    )
                elif receipt not in blob:
                    flags.append("Receipt route missing after the receipt URL was answered.")
            if cancel:
                cancel_status, _cancel_stored = normalize_page_url(cancel)
                if cancel_status != "ok":
                    flags.append(
                        "Cancel URL is not ready. Use an https URL with a hostname. "
                        "An http URL does not pass this check."
                    )
                elif cancel not in blob:
                    flags.append("Cancel route missing after the cancel URL was answered.")
            types_answer = (
                answer_map.get("allowedPaymentTypes")
                or answer_map.get("allowed_payment_types")
                or answer_map.get("payment_types")
                or ""
            )
            if types_answer:
                types_status, _types_stored = normalize_payment_types(types_answer)
                if types_status != "ok":
                    flags.append(
                        "allowedPaymentTypes is not ready. Use a listed payment type such as PANENTRY. "
                        "An unknown type such as VISA does not pass this check."
                    )
            types_in_blob = re.search(
                r"allowedpaymenttypes[\"']?\s*[:=]\s*(\[[^\]]*\]|[\"'][^\"']+[\"']|[A-Za-z0-9_,\s]+)",
                blob,
                re.I,
            )
            if types_in_blob:
                raw_types = types_in_blob.group(1).strip("[]\"' ")
                if raw_types and not raw_types.startswith("<"):
                    blob_status, _blob_stored = normalize_payment_types(raw_types.replace('"', "").replace("'", ""))
                    if blob_status == "invalid":
                        flags.append(
                            "Replacement allowedPaymentTypes uses an unknown payment type. "
                            "Use a listed type such as PANENTRY."
                        )
            if _inventory_sale_type(source_facts, answer_map) and not _replacement_keeps_sale(lowered):
                flags.append("Sale type dropped. AUTH_CAPTURE is not in the replacement excerpts.")
        else:
            flags.extend(jwt_claim_flags(blob))
            flags.extend(mle_lock_flags(blob))
            flags.extend(origin_flags(blob, answer_map))
        if kind == "tms":
            if "/tms/v2/customers" not in lowered:
                flags.append("TMS customer path missing. Accept Customer destination uses TMS REST manage.")
            leftover_hosted = (
                "gethostedprofilepage" in lowered.replace("_", "")
                or "accept.authorize.net/customer" in lowered
                or "test.authorize.net/customer" in lowered
            )
            if leftover_hosted:
                flags.append("Authorize.Net Accept Customer hosted profile page is still present.")
            payment_shown = inventoried in {"AIM", "ANET API", "SIM", "DPM", "Accept Hosted", "Accept.js", "Simple Checkout"}
            if not payment_shown and ("/pts/v2/payments" in lowered or "pts/v2/payments" in lowered):
                flags.append(
                    "Payment path present. Accept Customer has no payment action unless a payment product is also shown."
                )
            if "unified checkout" in lowered or "/uc/v1/sessions" in lowered:
                flags.append("Unified Checkout session present. Accept Customer destination is TMS REST manage.")
            writes_tms = "post " in lowered or "patch " in lowered or "post/" in lowered or "patch/" in lowered
            if writes_tms:
                if "encryptedrequest" not in lowered or "encryptedresponse" not in lowered:
                    flags.append("MLE shapes missing on the TMS manage POST or PATCH.")
                if "rsa-oaep-256" not in lowered:
                    flags.append("RSA-OAEP-256 is not named.")
        leftover_arb = re.search(
            r"ARB(?:Create|Update|Cancel|Get)Subscription",
            blob,
            re.I,
        )
        if leftover_arb:
            flags.append(
                "Authorize.Net ARB subscription calls are still present. Map them to Subscriptions REST."
            )
        if kind == "subscriptions":
            if "/rbs/v1" not in lowered:
                flags.append("Subscriptions path missing. ARB-only destination uses `/rbs/v1`.")
            payment_shown = inventoried in {
                "AIM",
                "ANET API",
                "SIM",
                "DPM",
                "Accept Hosted",
                "Accept.js",
                "Simple Checkout",
            }
            if not payment_shown and ("/pts/v2/payments" in lowered or "pts/v2/payments" in lowered):
                flags.append(
                    "Payment path present. ARB-only code has no payment action unless a payment product is also shown."
                )
            if "unified checkout" in lowered or "/uc/v1/sessions" in lowered:
                flags.append("Unified Checkout session present. ARB-only destination is Subscriptions REST.")
            writes_rbs = "post " in lowered or "post/" in lowered
            if writes_rbs:
                if "encryptedrequest" not in lowered or "encryptedresponse" not in lowered:
                    flags.append("MLE shapes missing on the Subscriptions POST.")
                if "rsa-oaep-256" not in lowered:
                    flags.append("RSA-OAEP-256 is not named.")
        leftover_reporting = REPORTING_CALLS.search(blob)
        if leftover_reporting:
            flags.append(
                "Authorize.Net reporting calls are still present. Map each shown method to the related VAS reporting REST call."
            )
        if kind == "reporting":
            if "/pts/v2/payments" in lowered or "pts/v2/payments" in lowered:
                flags.append("Payment path present. Reporting-only code locks to reporting REST, not Payments REST.")
            if "unified checkout" in lowered or "/uc/v1/sessions" in lowered:
                flags.append("Unified Checkout session present. Reporting-only code locks to reporting REST.")
            source_code = str(source_facts.get("code_blob") or source_facts.get("blob") or "")
            if re.search(r"get_?transaction_?details", source_code, re.I) and "/tss/v2/transactions" not in lowered:
                flags.append("getTransactionDetails replacement missing: GET /tss/v2/transactions/{id}.")
            if re.search(
                r"get_?transaction_?list(?:_?for_?customer)?|get_?unsettled_?transaction_?list",
                source_code,
                re.I,
            ) and "/tss/v2/searches" not in lowered:
                flags.append("Transaction list replacement missing: POST /tss/v2/searches.")
            if re.search(r"get_?settled_?batch_?list|get_?batch_?statistics", source_code, re.I) and (
                "/reporting/v3/payment-batch-summaries" not in lowered and "/reporting/v3/reports" not in lowered
            ):
                flags.append(
                    "Settled batch or batch statistics replacement missing: GET /reporting/v3/payment-batch-summaries."
                )
        if kind == "payment":
            if "encryptedrequest" not in lowered or "encryptedresponse" not in lowered:
                flags.append("MLE shapes missing on the direct REST payment.")
            if "rsa-oaep-256" not in lowered:
                flags.append("RSA-OAEP-256 is not named.")
            if "/pts/v2/payments" not in lowered and "pts/v2/payments" not in lowered:
                flags.append("Payment path missing. Direct API destination uses POST /pts/v2/payments.")
            if _inventory_sale_type(source_facts, answer_map) and not _replacement_keeps_sale(lowered):
                flags.append("Sale type dropped. AUTH_CAPTURE is not in the replacement excerpts.")
            follow_on = str(answer_map.get("follow_on") or "").lower()
            if "capture" in follow_on and "/captures" not in lowered:
                flags.append("Follow-on capture path missing after capture was answered.")
            if "refund" in follow_on and "/refunds" not in lowered:
                flags.append("Follow-on refund path missing after refund was answered.")
            if ("void" in follow_on or "reversal" in follow_on) and (
                "/voids" not in lowered and "/reversals" not in lowered
            ):
                flags.append("Follow-on void or reversal path missing after that follow-on was answered.")

        receipt_any = str(answer_map.get("receipt_url") or "")
        cancel_any = str(answer_map.get("cancel_url") or "")
        if receipt_any and normalize_page_url(receipt_any)[0] != "ok" and kind != "uc":
            flags.append(
                "Receipt URL is not ready. Use an https URL with a hostname. "
                "An http URL does not pass this check."
            )
        if cancel_any and normalize_page_url(cancel_any)[0] != "ok" and kind != "uc":
            flags.append(
                "Cancel URL is not ready. Use an https URL with a hostname. "
                "An http URL does not pass this check."
            )
        types_any = (
            answer_map.get("allowedPaymentTypes")
            or answer_map.get("allowed_payment_types")
            or answer_map.get("payment_types")
            or ""
        )
        if types_any and normalize_payment_types(types_any)[0] != "ok" and kind != "uc":
            flags.append(
                "allowedPaymentTypes is not ready. Use a listed payment type such as PANENTRY. "
                "An unknown type such as VISA does not pass this check."
            )

        amount = str(answer_map.get("amount") or source_facts.get("amount") or "")
        amount_dynamic = _amount_answer(answer_map)[0] == "dynamic" or source_facts.get("amount_mode") == "dynamic"
        if amount and not amount_dynamic and amount not in blob:
            flags.append("Amount changed or dropped with no matching answer in the excerpts.")
        flags.extend(_workstream_replacement_flags(source_facts, inventoried, companions, answer_map, blob))
        flags.extend(_assumed_merchant_flags(blob, lowered, answer_map, source_facts, source_blob))
        flags.extend(_copied_anet_solution_flags(blob, source_facts, answer_map))
        partner_now = partner_decision(source_facts, answer_map)
        if partner_now != "yes" and ("solutionid" in lowered or "solution_id" in lowered):
            if partner_now == "no":
                flags.append(
                    "Replacement adds `solutionId` after partner_integration was answered no. "
                    "Do not add `clientReferenceInformation.partner.solutionId` on a merchant path."
                )
            else:
                flags.append(
                    "Replacement adds `solutionId` while partner_integration is unanswered. "
                    "Ask and wait. Do not add `clientReferenceInformation.partner.solutionId` from silence."
                )

        blocked = bool(manual_move) and not ack_ok
        if blocked:
            flags.append(
                "CIM/ARB data-transfer acknowledgment is unanswered. "
                "Existing profile/subscription data needs the official PCI-compliant data transfer before this check can pass. "
                "This guide does not invent those steps."
            )
        if missing_source:
            flags.append(
                "`source_files` is required. CIM or ARB may be present, so this check cannot pass without the source excerpts."
            )
            blocked = True

        passed = not flags and not blocked
        lines = [
            "# Replacement check",
            "",
            "This check reads the excerpts the client passed. It does not rewrite the folder and does not send a payment.",
            "",
            f"- Inventoried product: `{inventoried or 'unidentified'}`",
            f"- Destination used: {resolved}",
            f"- Pass: `{'yes' if passed else 'no'}`",
        ]
        if kind == "uc":
            lines.append("- Unified Checkout session checks: applied.")
        else:
            lines.append("- Unified Checkout session checks: not applied for this destination.")
        if kind == "payment":
            lines.append("- Payment follow-on checks: applied.")
        else:
            lines.append("- Payment follow-on checks: not applied for this destination.")
        if kind == "tms":
            lines.append("- TMS manage checks: applied.")
        else:
            lines.append("- TMS manage checks: not applied for this destination.")
        if kind == "reporting":
            lines.append("- Reporting REST checks: applied.")
        else:
            lines.append("- Reporting REST checks: not applied for this destination.")
        if kind == "subscriptions":
            lines.append("- Subscriptions REST checks: applied.")
        else:
            lines.append("- Subscriptions REST checks: not applied for this destination.")
        lines.extend(["", "## CIM/ARB acknowledgment", ""])
        if manual_move:
            lines.append("- Detected: " + ", ".join(f"`{name}`" for name in manual_move))
            lines.append(
                "- Existing CIM profiles and ARB subscriptions need the official PCI-compliant data transfer to continue. "
                "This guide does not invent those steps."
            )
            if ack_ok:
                lines.append("- Acknowledgment: received. The official PCI-compliant data transfer is requested separately.")
            else:
                lines.append(
                    "- Acknowledgment: unanswered. Set `answers.cim_arb_manual_move_ack` to `yes` after the user acknowledges. "
                    "`check_replacement` cannot pass until then."
                )
            lines.append(
                "- The code and system changes for TMS and Subscriptions stay in scope. Only the existing stored data waits on the transfer."
            )
        elif missing_source:
            lines.append("- Source excerpts were not passed. CIM or ARB may be present. Pass `source_files`.")
        else:
            lines.append("- No CIM or ARB companion signals were detected in the source excerpts.")
        lines.append("")
        if legacy_refund_note:
            lines.extend(["## Authorize.Net follow-on path", "", f"- {legacy_refund_note}", ""])
        if flags:
            lines.append("## Flags")
            lines.append("")
            for flag in flags:
                lines.append(f"- {flag}")
        else:
            lines.append("No replacement flags from these excerpts.")
        remember_structured(
            "check",
            {
                "passed": passed,
                "flags": flags,
                "product": inventoried or product,
            },
        )
        return maybe_append(
            "\n".join(lines),
            "check",
            {"passed": passed, "flags": flags, "product": inventoried or product},
        )
