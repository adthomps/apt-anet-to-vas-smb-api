"""Open questions and start / go-live staging.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

from typing import Any

from anet_vas_smb_mcp.domain.common import NO_ANSWERS, YES_ANSWERS
from anet_vas_smb_mcp.domain.destination import (
    destination_id,
    is_hosted_uc_product,
    rewrite_flex_text,
)
from anet_vas_smb_mcp.domain.detection import (
    _detect_companions,
    _detect_product,
    has_anet_code_signal,
)
from anet_vas_smb_mcp.domain.facts import _collect_facts
from anet_vas_smb_mcp.domain.parsing import _parse_answers, _parse_files
from anet_vas_smb_mcp.domain.soap_signals import SOAP_CHARGE, SOAP_ENDPOINT
from anet_vas_smb_mcp.utils.multitenant import PER_TRANSACTION_QUESTIONS
from anet_vas_smb_mcp.utils.questionnaire import (
    QUESTIONNAIRE_IDS,
    questionnaire_questions,
    saved_cards_claimed,
    walk_product,
    wants_move_assessment,
)
from anet_vas_smb_mcp.utils.ready_answers import (
    normalize_answer_set,
    normalize_client_version,
    ready_bit,
    ready_lines,
)
from anet_vas_smb_mcp.utils.workstreams import (
    question_stage,
    workstream_ids,
)

CIM_ARB_ACK_KEYS = (
    "cim_arb_manual_move_ack",
    "cim_manual_move_ack",
    "arb_manual_move_ack",
    "manual_move_ack",
)


def cim_arb_ack_answered(answers: dict[str, Any]) -> bool:
    for key in CIM_ARB_ACK_KEYS:
        value = str(answers.get(key) or "").strip().lower()
        if value in YES_ANSWERS or value in {"acknowledged", "ack"}:
            return True
    return False


def companions_need_manual_move(companions: list[dict[str, Any]]) -> list[str]:
    needed: list[str] = []
    for item in companions or []:
        companion_id = str(item.get("id") or "")
        if companion_id in {"CIM", "ARB"} and companion_id not in needed:
            needed.append(companion_id)
    return needed


SIM_QUESTIONS = (
    (
        "country",
        "The Authorize.Net app does not show country. Unified Checkout needs country. What two-letter country should the session use?",
        True,
    ),
    (
        "locale",
        "The Authorize.Net app does not show locale. Unified Checkout needs locale. What locale should the session use?",
        True,
    ),
    (
        "origin",
        "The Authorize.Net app does not show the browser https origin. Unified Checkout needs an https targetOrigins value that matches the page. What exact https origin should the session use?",
        True,
    ),
    (
        "receipt_url",
        "The form does not show a receipt URL. A Merchant Interface receipt setting may still exist and is not proven by this source. What https receipt URL should the replacement use?",
        True,
    ),
    (
        "cancel_url",
        "The form does not show a cancel URL. What https cancel URL should the replacement use?",
        True,
    ),
    (
        "checkout_layout",
        "Unified Checkout can use an embedded widget, a Pay button, or card fields. Which checkout layout should this replacement use? Ask and wait. Do not assume a layout.",
        True,
    ),
    (
        "add_payment_types",
        "This app already offers the payment method the code shows. Card-only stays card-only until the merchant adds types. Add wallets, eCheck, PayPal, or other listed types? Answer yes or no. Silence is not a no.",
        True,
    ),
    (
        "save_credentials",
        "The form does not offer saved cards. Should the checkout offer a saved payment method? Existing CIM profiles still need the official PCI-compliant data transfer warning. Answer yes or no.",
        True,
    ),
    (
        "payer_auth",
        "The form does not run Payer Authentication. Should this checkout run 3-D Secure? Answer yes or no. Do not enable it because Unified Checkout can.",
        True,
    ),
    (
        "fulfillment_needs_webhook",
        "Does fulfillment wait for the shopper to return, or does it need the webhook uc.orders.transactionresults? Answer wait or webhook. Do not add a webhook from silence.",
        True,
    ),
    (
        "send_receipt_email",
        "The Authorize.Net email receipt does not carry over. Should the merchant send its own receipt email? Answer yes or no.",
        True,
    ),
)


def _checkout_lead(product: str, facts: dict[str, Any]) -> str:
    """Name the detected checkout shape. DPM with card inputs is not a SIM form."""
    if product == "DPM" or (product == "SIM and DPM" and facts.get("card_inputs")):
        return "This DPM page collects card inputs on the merchant site."
    if product == "Accept.js":
        return "This Accept.js page collects card inputs and tokenizes them."
    if product == "Accept Hosted":
        return "This Accept Hosted checkout uses a hosted payment page."
    if product in {"SIM", "SIM and DPM"}:
        return "This SIM hosted form has no card inputs on the merchant page."
    if facts.get("card_inputs"):
        return "This page collects card inputs on the merchant site."
    return "This checkout source does not show the missing field."


def _shape_question(product: str, qid: str, text: str, facts: dict[str, Any]) -> str:
    """Rewrite SIM-default question copy so it matches the detected product."""
    lead = _checkout_lead(product, facts)
    rewrites = {
        "receipt_url": (
            f"{lead} The source does not show a receipt URL. "
            "A Merchant Interface receipt setting may still exist and is not proven by this source. "
            "What https receipt URL should the replacement use?"
            if product == "SIM"
            else f"{lead} The source does not show a receipt URL. What https receipt URL should the replacement use?"
        ),
        "cancel_url": f"{lead} The source does not show a cancel URL. What https cancel URL should the replacement use?",
        "save_credentials": (
            f"{lead} The source does not offer saved cards. Should the checkout offer a saved payment method? "
            "Existing CIM profiles still need the official PCI-compliant data transfer warning. Answer yes or no."
        ),
        "payer_auth": (
            f"{lead} The source does not run Payer Authentication. Should this checkout run 3-D Secure? "
            "Answer yes or no. Do not enable it because Unified Checkout can."
        ),
        "checkout_layout": (
            f"{lead} Unified Checkout can use an embedded widget, a Pay button, or card fields. "
            "Which checkout layout should this replacement use? Ask and wait. Do not assume a layout."
        ),
        "country": f"{lead} The source does not show country. Unified Checkout needs country. What two-letter country should the session use?",
        "locale": f"{lead} The source does not show locale. Unified Checkout needs locale. What locale should the session use?",
        "origin": (
            f"{lead} The source does not show the browser https origin. Unified Checkout needs an https "
            "targetOrigins value that matches the page. What exact https origin should the session use?"
        ),
        "add_payment_types": (
            f"{lead} This app already offers the payment method the code shows. Unified Checkout can also "
            "offer wallets, eCheck, PayPal, and other listed types. Add any of those? Answer yes or no. Silence is not a no."
        ),
    }
    return rewrites.get(qid, text)


def _open_questions(product: str, facts: dict[str, Any], answers: dict[str, Any]) -> list[dict[str, Any]]:
    """Open questions, each tagged `stage`: `start` (needed to build in Sandbox) or `go_live`.

    No Authorize.Net code at all -> nothing to ask. A platform plugin swap asks no code questions.
    Values the code already shows (dynamic amount, return/cancel URLs in config) are not asked.
    """
    facts = facts or {}
    companions = list(facts.get("companions") or [])
    code_product = str(facts.get("code_product") or product or "").strip() or "unidentified"
    ws_ids = workstream_ids(product, facts, companions, answers) if facts else []
    signal = has_anet_code_signal(facts) if facts else False
    if (
        facts.get("paths")
        and code_product in {"unidentified", ""}
        and not companions
        and not signal
        and "plugin_swap" not in ws_ids
        and not facts.get("partner_shown")
        and not wants_move_assessment(answers)
    ):
        return []
    custom_beside_plugin = any(
        ws in ws_ids for ws in ("checkout", "server_charge", "webhooks", "reporting")
    )
    if "plugin_swap" in ws_ids and not custom_beside_plugin:
        keep = {
            "product",
            "partner_integration",
            "vas_solution_id",
            "cim_arb_manual_move_ack",
            *QUESTIONNAIRE_IDS,
        }
        questions = [q for q in _open_questions_core(product, facts, answers) if q["id"] in keep]
    else:
        questions = _open_questions_core(product, facts, answers)
        drop: set[str] = set()
        if facts.get("amount_mode") == "dynamic":
            drop.add("amount")
        if facts.get("receipt_url"):
            drop.add("receipt_url")
        if facts.get("cancel_url"):
            drop.add("cancel_url")
        if facts.get("multi_tenant"):
            drop.update(PER_TRANSACTION_QUESTIONS)
        questions = [q for q in questions if q["id"] not in drop]
        answered = set(normalize_answer_set(answers)["ready_keys"])
        have = {q["id"] for q in questions}
        if "webhooks" in ws_ids and product not in {"Silent Post", "Relay Response"}:
            if "webhook_url" not in answered and "webhook_url" not in have:
                questions.append(
                    {
                        "id": "webhook_url",
                        "question": "The code has a Silent Post, Authorize.Net webhook, or relay handler. What https URL should receive the VAS webhooks?",
                        "required": True,
                    }
                )
            if "health_check_url" not in answered and "health_check_url" not in have:
                questions.append(
                    {"id": "health_check_url", "question": "What healthCheckUrl should the VAS webhook subscription use?", "required": True}
                )
    have = {q["id"] for q in questions}
    for item in questionnaire_questions(code_product, facts, answers, has_signal=signal):
        if item["id"] not in have:
            questions.append(item)
            have.add(item["id"])
    for question in questions:
        question["stage"] = question_stage(str(question["id"]))
    return questions


def question_groups(questions: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    start = [q for q in questions if q.get("stage", question_stage(str(q.get("id")))) == "start"]
    later = [q for q in questions if q not in start]
    return start, later


def grouped_question_lines(questions: list[dict[str, Any]]) -> list[str]:
    """`### Needed to start` then `### Needed before go-live`, one `- `id`: text` line each."""
    start, later = question_groups(questions)
    lines = ["### Needed to start", ""]
    lines.extend(f"- `{q['id']}`: {q['question']}" for q in start)
    if not start:
        lines.append("- None. The Sandbox build can start.")
    if later:
        lines.extend(["", "### Needed before go-live", ""])
        lines.extend(f"- `{q['id']}`: {q['question']}" for q in later)
    return lines


def _open_questions_core(product: str, facts: dict[str, Any], answers: dict[str, Any]) -> list[dict[str, Any]]:
    state = normalize_answer_set(answers)
    answered = set(state["ready_keys"])
    questions: list[dict[str, Any]] = []

    def add(qid: str, text: str, required: bool) -> None:
        if qid not in answered:
            questions.append({"id": qid, "question": text, "required": required})

    if not facts.get("environment") and "environment" not in answered:
        add("environment", "The source does not show Sandbox or Production. Which environment should the replacement draft first?", True)
    if not facts.get("language") and "language" not in answered:
        add("language", "The source does not show the implementation language. Which language should the coding start use?", True)
    if (not facts.get("jwt_form") and "jwt_form" not in answered) or "jwt_form" in state["invalid"]:
        add(
            "jwt_form",
            "Which JWT form should the replacement use: P12 certificate, shared secret key pair, or REST Client SDK? "
            "JWT is the only auth. No form is assumed. The code did not show the form.",
            True,
        )
    form_answer = str(answers.get("jwt_form") or facts.get("jwt_form") or "").strip().lower()
    if form_answer in {"rest_sdk", "sdk", "rest client sdk"}:
        add(
            "sdk_signing_key",
            "Which signing key should the REST Client SDK use: P12 certificate or shared secret key pair? "
            "The SDK does not replace those keys. Ask and wait.",
            True,
        )
        add(
            "sdk_new_package",
            "Does this environment ban a new package? Answer yes or no. Wait before the coding start assumes the REST Client SDK can be installed.",
            True,
        )
        add(
            "sdk_tls_proxy",
            "Does this environment use a TLS-inspecting proxy? Answer yes or no. Wait before the coding start assumes the REST Client SDK can reach the locked host.",
            True,
        )
    dest_now = destination_id(product, facts, answers=answers)
    hosted_start = is_hosted_uc_product(product) or dest_now == "unified_checkout"
    flex_start = dest_now == "flex"
    if hosted_start or flex_start:
        fields = set(facts.get("fields_present") or [])
        for qid, text, required in SIM_QUESTIONS:
            if flex_start and qid == "checkout_layout":
                continue
            if qid == "country" and facts.get("country"):
                continue
            if qid == "locale" and facts.get("locale"):
                continue
            if qid == "origin" and facts.get("origin"):
                continue
            if qid == "receipt_url" and "x_receipt_link_url" in fields:
                continue
            if qid == "cancel_url" and "x_cancel_url" in fields:
                continue
            companion_ids = {str(item.get("id") or "") for item in facts.get("companions") or []}
            if qid == "payer_auth" and (facts.get("payer_auth_shown") or "payer_authentication" in companion_ids):
                continue
            if qid == "save_credentials" and (facts.get("saved_cards_shown") or "CIM" in companion_ids):
                continue
            if qid == "send_receipt_email" and facts.get("receipt_email_shown"):
                continue
            question_text = _shape_question(product, qid, text, facts)
            if flex_start:
                question_text = rewrite_flex_text(question_text)
            add(qid, question_text, required)
        if not facts.get("currency"):
            add("currency", "Neither the form nor the page shows a currency. What currency should the session use?", True)
        if not facts.get("amount"):
            add("amount", "The source does not show an amount. What amount should the session use?", True)
        code_now = str(facts.get("code_product") or product or "")
        if code_now in {"unidentified", ""}:
            add(
                "product",
                "The excerpts did not identify the product. Which Authorize.Net integration is this? This answer is a user claim, not a code signal.",
                True,
            )
        if "locale" in state["invalid"]:
            rewritten = False
            for item in questions:
                if item["id"] == "locale":
                    item["question"] = (
                        "That answer is not a locale tag. Confirm a locale tag such as en_US. "
                        "Do not store the language word."
                    )
                    rewritten = True
                    break
            if not rewritten:
                add(
                    "locale",
                    "That answer is not a locale tag. Confirm a locale tag such as en_US. Do not store the language word.",
                    True,
                )
        if any(key in state["invalid"] for key in ("origin", "targetorigins", "https_origin")):
            rewritten = False
            for item in questions:
                if item["id"] == "origin":
                    item["question"] = (
                        "That origin is not ready. Use an https hostname, https://localhost, "
                        "or a changing public https origin runtime rule. Do not use http or an IP address."
                    )
                    rewritten = True
                    break
            if not rewritten:
                add(
                    "origin",
                    "That origin is not ready. Use an https hostname, https://localhost, or a changing public https origin runtime rule. Do not use http or an IP address.",
                    True,
                )
        version_raw = answers.get("client_version") or answers.get("clientVersion") or ""
        if version_raw and normalize_client_version(version_raw)[0] == "invalid":
            add(
                "client_version",
                "clientVersion pin must be MAJOR or MAJOR.MINOR. Free-text such as exclude is not a pin. Omit is the default.",
                True,
            )
        menu_invalid = {
            "checkout_layout": (
                "That layout is not ready. Answer embedded widget, Pay button, or card fields."
            ),
            "add_payment_types": (
                "That payment-type answer is not ready. Answer yes or no. Silence is not a no. "
                "Card-only stays card-only until the merchant adds types."
            ),
            "save_credentials": "That saved-card answer is not ready. Answer yes or no.",
            "payer_auth": "That 3-D Secure answer is not ready. Answer yes or no.",
            "send_receipt_email": "That receipt-email answer is not ready. Answer yes or no.",
            "fulfillment_needs_webhook": (
                "That fulfillment answer is not ready. Answer wait or webhook. Do not add a webhook from silence."
            ),
        }
        for key, text in menu_invalid.items():
            if key not in state["invalid"]:
                continue
            rewritten = False
            for item in questions:
                if item["id"] == key:
                    item["question"] = text
                    rewritten = True
                    break
            if not rewritten:
                add(key, text, True)
    elif product in {"AIM", "ANET API"} or dest_now == "rest_api":
        if not facts.get("x_type"):
            add("capture", "The source does not show AUTH_CAPTURE or AUTH_ONLY. Should the VAS payment capture, or authorize only?", True)
        if not facts.get("billing_shown"):
            add("bill_to", "The source does not show bill-to fields. Does this payment need bill-to for AVS? Answer yes or no, and give the fields if yes.", True)
        add("follow_on", "The source does not show follow-on capture, refund, or void. Which of those does the replacement need?", True)
        if not facts.get("amount") and facts.get("amount_mode") != "dynamic":
            add("amount", "The source does not show an amount. What amount should the payment use?", True)
        if not facts.get("currency"):
            add("currency", "The source does not show a currency. What currency should the payment use?", True)
    elif product == "Simple Checkout":
        if not facts.get("link_shape"):
            add("link_shape", "The source does not show button, link, or QR. Which one should Pay by Link use?", True)
        add("amount_mode", "Should Pay by Link keep a fixed amount, or let the payer set the amount?", True)
    elif product in {"Silent Post", "Relay Response"}:
        add("webhook_url", "What https webhook URL should receive the VAS events?", True)
        add("webhook_events", "Which official webhook events should the subscription use?", True)
        add("health_check_url", "What healthCheckUrl should the subscription use?", True)
    elif product == "ARB" or dest_now == "subscriptions":
        if not facts.get("amount") and facts.get("amount_mode") != "dynamic":
            add("amount", "The source does not show an amount. What amount should the subscription plan use?", True)
        if not facts.get("currency"):
            add("currency", "The source does not show a currency. What currency should the subscription plan use?", True)
    elif product in {"unidentified", ""}:
        add("product", "The excerpts did not identify the product. Which Authorize.Net integration is this?", True)
    blob = str(facts.get("code_blob") or facts.get("blob") or "")
    if SOAP_ENDPOINT.search(blob) and SOAP_CHARGE.search(blob) and product not in {"AIM", "ANET API"}:
        add(
            "soap_charge_api",
            "The excerpts show SOAP used as a charge API. SOAP is not the Payment API. "
            "Which current integration should this charge use? Do not invent a SOAP payment destination.",
            True,
        )
    if not facts.get("partner_shown"):
        add(
            "partner_integration",
            "The code and the answers do not show a partner or technology-partner integration. "
            "Is this a partner integration? Do not add `clientReferenceInformation.partner.solutionId` "
            "because a usual partner option exists. OAuth stays out. Answer yes or no.",
            True,
        )
    if facts.get("multi_tenant"):
        add(
            "vas_boarding_scope",
            "The code holds Authorize.Net credentials per tenant. Is VAS SMB boarding or partner onboarding of your "
            "merchants in scope for this move, or does each tenant bring its own VAS SMB credentials? This MCP does not "
            "invent a boarding API; ask the partner team for the official partner onboarding documentation.",
            True,
        )
    if partner_decision(facts, answers) == "yes" and not str(answers.get("vas_solution_id") or answers.get("solutionId") or "").strip():
        add(
            "vas_solution_id",
            "A partner or technology-partner path is shown or answered yes. What VAS `solutionId` should "
            "`clientReferenceInformation.partner.solutionId` use? Do not copy an Authorize.Net solution id. Ask and wait.",
            True,
        )
    if not facts.get("secret_stores"):
        add(
            "secret_store",
            "The excerpts do not show the merchant secret store. Where should `VAS_SMB_*` names be placed? "
            "Do not write a new secret-file layout. Do not copy `.env.example` to `.env` unless that is the store you name.",
            True,
        )
    if str(answers.get("fulfillment_needs_webhook") or "").lower() in {"webhook", "yes"}:
        add("webhook_url", "Fulfillment needs a webhook. What https webhook URL should the subscription use?", True)
        add("health_check_url", "What healthCheckUrl should the webhook subscription use?", True)
    manual_move = companions_need_manual_move(list(facts.get("companions") or []))
    if saved_cards_claimed(answers) and not manual_move:
        manual_move = ["claimed saved cards or subscriptions"]
    if str(facts.get("code_product") or product or "") == "Accept Customer" and "CIM" not in manual_move:
        manual_move = list(manual_move) + ["CIM"]
    if str(facts.get("code_product") or product or "") == "ARB" and "ARB" not in manual_move:
        manual_move = list(manual_move) + ["ARB"]
    if manual_move and not cim_arb_ack_answered(answers):
        named = " and ".join(manual_move)
        add(
            "cim_arb_manual_move_ack",
            f"{'Inventory detected' if named != 'claimed saved cards or subscriptions' else 'The user claimed'} {named}. "
            "Acknowledge that the official PCI-compliant data transfer of existing "
            "profile/subscription data is required before `check_replacement` can pass. "
            "This guide does not invent those steps. Answer yes to acknowledge.",
            True,
        )
    return questions


def partner_decision(facts: dict[str, Any], answers: dict[str, Any]) -> str:
    if facts.get("partner_shown"):
        return "yes"
    raw = str(
        answers.get("partner_integration")
        or answers.get("partner")
        or answers.get("is_partner")
        or ""
    ).strip().lower()
    if raw in YES_ANSWERS:
        return "yes"
    if raw in NO_ANSWERS:
        return "no"
    return ""


def secret_store_decision(facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    answered = str(answers.get("secret_store") or "").strip()
    if answered:
        return [answered]
    return list(facts.get("secret_stores") or [])


def _constraint_lines(facts: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    partner = partner_decision(facts, answers)
    if partner == "yes":
        lines.append(
            "- Partner integration: yes. Keep `VAS_SMB_SOLUTION_ID` as a placeholder on "
            "`clientReferenceInformation.partner.solutionId`. Do not invent the value."
        )
    elif partner == "no":
        lines.append(
            "- Partner integration: no. Do not add `clientReferenceInformation.partner.solutionId`."
        )
    else:
        lines.append(
            "- Partner integration: unanswered. Ask before requiring "
            "`clientReferenceInformation.partner.solutionId`. OAuth stays out."
        )
    stores = secret_store_decision(facts, answers)
    if stores:
        lines.append("- Secret store: " + ", ".join(f"`{name}`" for name in stores))
        lines.append("- Place `VAS_SMB_*` names in that store. Do not write a new secret-file layout.")
    else:
        lines.append(
            "- Secret store: unanswered. Ask before a coding start writes config. "
            "Do not copy `.env.example` to `.env` unless that is the store the inventory showed."
        )
    lines.extend(ready_lines(answers, facts))
    product = ""
    if facts:
        code_product, _evidence, _missing = _detect_product(facts, "")
        facts = dict(facts)
        facts["companions"] = facts.get("companions") or _detect_companions(facts, "")
        facts["code_product"] = code_product
        product = walk_product(code_product, answers)
    questions = _open_questions(product or "unidentified", facts, answers) if facts else []
    ready = ready_bit(product or "unidentified", facts, answers, questions) if facts else False
    lines.append(f"- Ready for coding start: `{'yes' if ready else 'no'}`")
    return lines


def replacement_constraint_lines(files: str = "", answers: str = "") -> list[str] | str:
    answer_map = _parse_answers(answers)
    if isinstance(answer_map, str):
        return answer_map
    facts: dict[str, Any] = {}
    if files.strip():
        parsed = _parse_files(files)
        if isinstance(parsed, str):
            return parsed
        usable = [item for item in parsed if not item.get("refused")]
        if usable:
            facts = _collect_facts(usable)
    return _constraint_lines(facts, answer_map)
