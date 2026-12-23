"""Typed MCP tool arguments with JSON-string backward compatibility.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator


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


EnvironmentName = Annotated[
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
StyleName = Annotated[Literal["", "overview", "hosted", "custom"], BeforeValidator(_normalize_style)]
AuthModeName = Annotated[
    Literal[
        "",
        "overview",
        "jwt",
        "p12",
        "shared_secret",
        "rest_sdk",
        "http_signature",
        "oauth",
        "signature",
        "both",
    ],
    BeforeValidator(_normalize_auth_mode),
]
PathModeName = Annotated[
    Literal["", "modify_existing", "build_new"],
    BeforeValidator(_normalize_path_mode),
]
TopicName = Annotated[Literal["", "overview", "hosts"], BeforeValidator(_normalize_topic)]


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
