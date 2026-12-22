"""Parse inventory files, answers, and redacted excerpts.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import json
import re
from typing import Any

from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.redact import mask_named_values

EXCERPT_LIMIT = 12000


REDACTION = "<redacted>"


SECRET_ASSIGN = re.compile(
    r"(?i)\b((?:anet_)?(?:signature_key|transaction_key|tran_key|api_key|secret_key|secret|password|p12_password)|"
    r"vas_smb_(?:secret_key|p12_password))\b(\s*[:=]\s*)([\"']?)([^\s\"',;]+)(\3)"
)


def _parse_files(files: str) -> list[dict[str, Any]] | str:
    raw = files.strip()
    if not raw:
        return "Pass `files` as a JSON list of {\"path\": \"...\", \"excerpt\": \"...\"}."
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "Could not parse `files` as JSON. Pass a JSON list of path and excerpt."
    if isinstance(data, dict):
        data = data.get("files") or data.get("items") or []
    if not isinstance(data, list) or not data:
        return "Pass `files` as a non-empty JSON list of path and excerpt."
    parsed: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if is_secret_path_name(path):
            parsed.append({"path": path, "refused": True})
            continue
        excerpt = str(item.get("excerpt") or "")
        truncated = len(excerpt) > EXCERPT_LIMIT
        if truncated:
            excerpt = excerpt[:EXCERPT_LIMIT]
        excerpt, redacted = _redact(excerpt)
        parsed.append(
            {
                "path": path,
                "excerpt": excerpt,
                "truncated": truncated,
                "redacted": redacted,
            }
        )
    return parsed


def _redact(text: str) -> tuple[str, bool]:
    redacted = False

    def replace(match: re.Match[str]) -> str:
        nonlocal redacted
        redacted = True
        quote = match.group(3) or ""
        return f"{match.group(1)}{match.group(2)}{quote}{REDACTION}{quote}"

    text = SECRET_ASSIGN.sub(replace, text)
    # Also mask camelCase, JSON, XML, and setter forms (transactionKey, "SharedSecret": "...").
    text, named = mask_named_values(text)
    return text, redacted or named


def _parse_answers(answers: str) -> dict[str, Any] | str:
    if not answers.strip():
        return {}
    try:
        data = json.loads(answers)
    except json.JSONDecodeError:
        return "Could not parse `answers` as JSON. Pass an object of question ids to answers."
    if not isinstance(data, dict):
        return "Pass `answers` as a JSON object."
    return {str(key): data[key] for key in data}

