"""Typed MCP tool arguments with JSON-string backward compatibility.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field


def _norm_token(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _normalize_environment(value: Any) -> str:
    key = _norm_token(value)
    aliases = {
        "prod": "production",
        "sandbox": "sandbox",
        "production": "production",
        "live": "live",
    }
    return aliases.get(key, key)


def _normalize_vas_environment(value: Any) -> str:
    key = _normalize_environment(value)
    aliases = {
        "": "",
        "sandbox": "sandbox",
        "cas": "sandbox",
        "test": "sandbox",
        "apitest": "sandbox",
        "anet_sandbox": "sandbox",
        "production": "production",
        "live": "production",
        "anet_production": "production",
    }
    return aliases.get(key, key)


def _normalize_style(value: Any) -> str:
    return _norm_token(value)


def _normalize_auth_mode(value: Any) -> str:
    key = _norm_token(value)
    aliases = {
        "sharedsecret": "shared_secret",
        "shared_secret": "shared_secret",
        "restsdk": "rest_sdk",
        "httpsignature": "http_signature",
        "http_signature": "http_signature",
    }
    return aliases.get(key, key)


def _normalize_path_mode(value: Any) -> str:
    return _norm_token(value)


def _normalize_topic(value: Any) -> str:
    return _norm_token(value)


def _normalize_action(value: Any) -> str:
    return _norm_token(value) or "load"


def _normalize_format(value: Any) -> str:
    return _norm_token(value) or "markdown"


EnvironmentGuideTopic = Annotated[
    Literal[
        "",
        "overview",
        "all",
        "sandbox",
        "production",
        "live",
        "anet_sandbox",
        "anet_production",
        "apitest",
        "cas",
        "test",
        "hosts",
    ],
    BeforeValidator(_normalize_environment),
]
VasEnvironmentName = Annotated[
    str,
    BeforeValidator(_normalize_vas_environment),
    Field(description="sandbox | production"),
]
EnvironmentName = VasEnvironmentName
StyleName = Annotated[Literal["", "overview", "hosted", "custom"], BeforeValidator(_normalize_style)]
AuthModeName = Annotated[
    str,
    BeforeValidator(_normalize_auth_mode),
    Field(description="overview | jwt | p12 | shared_secret | rest_sdk"),
]
PathModeName = Annotated[
    Literal["", "modify_existing", "build_new"],
    BeforeValidator(_normalize_path_mode),
]
TopicName = Annotated[Literal["", "overview", "hosts"], BeforeValidator(_normalize_topic)]
TemplateTypeName = Annotated[
    str,
    Field(
        description=(
            "basic_payment | jwt_auth | uc_session | uc_browser | flex_session | payment_token | "
            "partner_solution_id | environment_switch | webhook_verifier | anet_refund_only_guard | "
            "cim_to_tms | arb_to_subscriptions | mle_middleware | db_id_migration | sandbox_smoke_script"
        )
    ),
]
FlowName = Annotated[
    str,
    Field(
        description=(
            "uc_capture_complete | flex_token_payment | custom_rest_payment_refund_void | "
            "cim_to_tms | arb_to_rbs | webhook_subscribe_verify | pay_by_link_pointer | "
            "invoicing_pointer | reporting_transaction_search | echeck_debit"
        )
    ),
]
SampleIdName = Annotated[
    str,
    Field(
        description=(
            "uc_session | flex_session | payment_sale | echeck_debit | payment_token | "
            "payment_capture | payment_refund | payment_void | tms_customer | tms_payment_instrument | "
            "rbs_plan | rbs_subscription | webhook_subscribe | jwt_headers | pay_by_link_pointer | "
            "invoice_pointer | tss_search"
        )
    ),
]
AudienceName = Annotated[
    str,
    Field(description="merchant_developer | isv_developer | sales_engineer | merchant_owner | support"),
]
SymptomName = Annotated[
    str,
    Field(
        description=(
            "free text or wrong_host | auth_mismatch | http_401 | webhook_signature | "
            "capture_context_expiry | flex_uc_mixup | session_400 | anet_refund_after_cutover | "
            "recurring_not_charging | jwt_auth_requested | anet_host_still_in_use | overview"
        )
    ),
]
MoveStateAction = Annotated[
    Literal["load", "save"],
    BeforeValidator(_normalize_action),
    Field(description="load | save"),
]
MoveStateConfirm = Annotated[str, Field(description="yes to write")]
BacklogFormat = Annotated[
    Literal["markdown", "csv", "json"],
    BeforeValidator(_normalize_format),
    Field(description="markdown | csv | json"),
]


class FileExcerpt(BaseModel):
    path: str
    excerpt: str = ""
    refused: bool | None = None


class FileProposal(BaseModel):
    path: str
    content: str = ""


def coerce_json_text(value: Any) -> str:
    """Accept a JSON string, list, or object and return JSON text for handlers."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, BaseModel):
        return json.dumps(value.model_dump(exclude_none=True), ensure_ascii=True)
    if isinstance(value, list):
        rows = []
        for item in value:
            if isinstance(item, BaseModel):
                rows.append(item.model_dump(exclude_none=True))
            else:
                rows.append(item)
        return json.dumps(rows, ensure_ascii=True)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=True)
    return str(value)


JsonText = Annotated[str, BeforeValidator(coerce_json_text)]
