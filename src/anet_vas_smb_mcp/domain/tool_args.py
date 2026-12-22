"""Typed MCP tool arguments with JSON-string backward compatibility.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator

EnvironmentName = Literal[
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
]
StyleName = Literal["", "overview", "hosted", "custom"]
AuthModeName = Literal["", "overview", "jwt", "p12", "shared_secret", "rest_sdk", "http_signature"]
PathModeName = Literal["", "modify_existing", "build_new"]
TopicName = Literal["", "overview", "hosts"]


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
