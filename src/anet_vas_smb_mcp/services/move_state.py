"""Optional opt-in workspace ledger for a move across sessions.

``ANET_MOVE_STATE.json`` is written only when the user sets ``confirm=yes``.
Confirmed answers are labeled code-derived or user claim. Secret-looking keys
are dropped. This module does not send a payment.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.redact import mask_named_values, mask_text
from anet_vas_smb_mcp.utils.target import path_within_any_root
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

STATE_FILENAME = "ANET_MOVE_STATE.json"
YES = {"yes", "y", "true", "1"}

_SECRET_KEY_MARKERS = (
    "secret",
    "password",
    "passwd",
    "token",
    "private_key",
    "p12",
    "transaction_key",
    "signature_key",
    "api_key",
)


def _yes(value: str) -> bool:
    return str(value or "").strip().lower() in YES


def _secret_key(name: str) -> bool:
    lowered = name.lower().replace("-", "_")
    return any(marker in lowered for marker in _SECRET_KEY_MARKERS)


def _clean_map(raw: Any, source: str) -> dict[str, dict[str, str]]:
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, dict[str, str]] = {}
    for key, value in raw.items():
        name = str(key or "").strip()
        if not name or _secret_key(name):
            continue
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=True)
        text, _changed = mask_named_values(text)
        cleaned[name] = {"value": mask_text(text), "source": source}
    return cleaned


def _parse_object(raw: str) -> dict[str, Any] | str:
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return "Could not parse JSON for the move-state ledger."
    if not isinstance(data, dict):
        return "Pass a JSON object."
    return data


def _resolve_root(root: str, workspace_roots: list[str] | None, scan_target: str) -> Path | str:
    text = (root or "").strip()
    if not text:
        return "Pass `root` as an existing directory inside the workspace or the resolved scan target."
    try:
        path = Path(text).expanduser().resolve()
    except (OSError, RuntimeError):
        return f"Root {quote_untrusted(text)} could not be resolved."
    if not path.is_dir():
        return f"Root {quote_untrusted(path)} must be an existing directory."
    allowed = [item for item in (workspace_roots or []) if str(item).strip()]
    if scan_target:
        allowed.append(scan_target)
    if workspace_roots is not None and not path_within_any_root(path, allowed):
        return "Root must stay inside the client's workspace roots or the resolved scan target."
    target = path / STATE_FILENAME
    if is_secret_path_name(str(target)):
        return "The move-state file path was refused."
    return path


def save_move_state(
    *,
    root: str,
    answers: str = "",
    code_answers: str = "",
    enhancements: str = "",
    workstreams: str = "",
    confirm: str = "",
    workspace_roots: list[str] | None = None,
    scan_target: str = "",
) -> str:
    if not _yes(confirm):
        return (
            "# Move state refused\n\n"
            "Writing `ANET_MOVE_STATE.json` needs explicit opt-in. "
            "Set `confirm` to `yes` after the user asks to keep the ledger."
        )
    resolved = _resolve_root(root, workspace_roots, scan_target)
    if isinstance(resolved, str):
        return "# Move state refused\n\n" + resolved
    user_map = _parse_object(answers)
    if isinstance(user_map, str):
        return "# Move state refused\n\n" + user_map
    code_map = _parse_object(code_answers)
    if isinstance(code_map, str):
        return "# Move state refused\n\n" + code_map
    enhance = _parse_object(enhancements)
    if isinstance(enhance, str):
        return "# Move state refused\n\n" + enhance
    streams = _parse_object(workstreams)
    if isinstance(streams, str):
        return "# Move state refused\n\n" + streams
    payload = {
        "version": 1,
        "answers": {
            **_clean_map(code_map, "code-derived"),
            **_clean_map(user_map, "user claim"),
        },
        "enhancements": {str(k): mask_text(str(v)) for k, v in enhance.items() if not _secret_key(str(k))},
        "workstreams": {str(k): mask_text(str(v)) for k, v in streams.items() if not _secret_key(str(k))},
    }
    path = resolved / STATE_FILENAME
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return (
        "# Move state saved\n\n"
        f"- File: `{STATE_FILENAME}`\n"
        f"- Root: {quote_untrusted(resolved)}\n"
        "- Answers stay labeled code-derived or user claim.\n"
        "- Secret-looking keys were not stored.\n"
        "- This MCP does not send a payment."
    )


def load_move_state(
    *,
    root: str,
    workspace_roots: list[str] | None = None,
    scan_target: str = "",
) -> str:
    resolved = _resolve_root(root, workspace_roots, scan_target)
    if isinstance(resolved, str):
        return "# Move state refused\n\n" + resolved
    path = resolved / STATE_FILENAME
    if not path.is_file():
        return (
            "# Move state\n\n"
            f"No `{STATE_FILENAME}` in {quote_untrusted(resolved)}. "
            "The ledger is optional and is written only after `confirm=yes`."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "# Move state refused\n\nThe move-state file could not be read as JSON."
    if not isinstance(data, dict):
        return "# Move state refused\n\nThe move-state file is not a JSON object."
    return (
        "# Move state\n\n"
        f"- File: `{STATE_FILENAME}`\n"
        f"- Root: {quote_untrusted(resolved)}\n\n"
        "```json\n"
        + json.dumps(data, indent=2, ensure_ascii=True)
        + "\n```\n"
    )
