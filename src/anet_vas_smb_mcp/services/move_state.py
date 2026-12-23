"""Optional opt-in workspace ledger for a move across sessions.

``ANET_MOVE_STATE.json`` is written only when the user sets ``confirm=yes``.
Confirmed answers are labeled code-derived or user claim. Secret-looking keys
are dropped. This module does not send a payment.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from anet_vas_smb_mcp.domain.secret_paths import is_secret_path_name
from anet_vas_smb_mcp.utils.redact import SECRET_NAME, mask_named_values, mask_text
from anet_vas_smb_mcp.utils.target import path_within_any_root
from anet_vas_smb_mcp.utils.untrusted import UNTRUSTED_SCAN_BANNER, quote_untrusted

STATE_FILENAME = "ANET_MOVE_STATE.json"
YES = {"yes", "y", "true", "1"}
MAX_STATE_BYTES = 65_536

_SECRET_KEY_MARKERS = (
    "secret",
    "password",
    "passwd",
    "token",
    "privatekey",
    "p12",
    "transactionkey",
    "signaturekey",
    "apikey",
    "transkey",
    "trankey",
    "clientkey",
)
_SECRET_NAME_RE = re.compile(SECRET_NAME, re.IGNORECASE)


def _yes(value: str) -> bool:
    return str(value or "").strip().lower() in YES


def _secret_key(name: str) -> bool:
    compact = re.sub(r"[^a-z0-9]", "", name.lower())
    if any(marker in compact for marker in _SECRET_KEY_MARKERS):
        return True
    return bool(_SECRET_NAME_RE.fullmatch(name.strip()))


def _state_file(resolved: Path) -> Path | str:
    path = resolved / STATE_FILENAME
    if path.is_symlink():
        return "The move-state file must not be a symlink."
    try:
        parent = path.resolve(strict=False).parent
    except (OSError, RuntimeError):
        return "The move-state file path could not be resolved."
    if parent != resolved:
        return "The move-state file must stay inside the chosen root."
    if is_secret_path_name(str(path)):
        return "The move-state file path was refused."
    return path


def _mask_loaded(data: Any) -> Any:
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for key, value in data.items():
            name = str(key)
            if _secret_key(name):
                continue
            cleaned[name] = _mask_loaded(value)
        return cleaned
    if isinstance(data, list):
        return [_mask_loaded(item) for item in data]
    if isinstance(data, str):
        masked, _changed = mask_named_values(data)
        return mask_text(masked)
    return data


def _clean_map(raw: Any, source: str) -> dict[str, dict[str, str]]:
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, dict[str, str]] = {}
    for key, value in raw.items():
        name = str(key or "").strip()
        if not name or _secret_key(name):
            continue
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=True)
        text, _changed = mask_named_values(f"{name}={text}")
        if text.lower().startswith(name.lower() + "="):
            text = text.split("=", 1)[1]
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
    checked = _state_file(path)
    if isinstance(checked, str):
        return checked
    return path


def validate_move_state_write(
    *,
    root: str,
    answers: str = "",
    code_answers: str = "",
    enhancements: str = "",
    workstreams: str = "",
    workspace_roots: list[str] | None = None,
    scan_target: str = "",
) -> str | None:
    """Return a refusal when root or JSON is invalid. Does not write."""
    resolved = _resolve_root(root, workspace_roots, scan_target)
    if isinstance(resolved, str):
        return "# Move state refused\n\n" + resolved
    for raw in (answers, code_answers, enhancements, workstreams):
        parsed = _parse_object(raw)
        if isinstance(parsed, str):
            return "# Move state refused\n\n" + parsed
    return None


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
    refused = validate_move_state_write(
        root=root,
        answers=answers,
        code_answers=code_answers,
        enhancements=enhancements,
        workstreams=workstreams,
        workspace_roots=workspace_roots,
        scan_target=scan_target,
    )
    if refused:
        return refused
    resolved = _resolve_root(root, workspace_roots, scan_target)
    if isinstance(resolved, str):
        return "# Move state refused\n\n" + resolved
    user_map = _parse_object(answers)
    code_map = _parse_object(code_answers)
    enhance = _parse_object(enhancements)
    streams = _parse_object(workstreams)
    if not (
        isinstance(user_map, dict)
        and isinstance(code_map, dict)
        and isinstance(enhance, dict)
        and isinstance(streams, dict)
    ):
        return "# Move state refused\n\nCould not parse JSON for the move-state ledger."
    payload = {
        "version": 1,
        "answers": {
            **_clean_map(code_map, "code-derived"),
            **_clean_map(user_map, "user claim"),
        },
        "enhancements": {str(k): mask_text(str(v)) for k, v in enhance.items() if not _secret_key(str(k))},
        "workstreams": {str(k): mask_text(str(v)) for k, v in streams.items() if not _secret_key(str(k))},
    }
    path = _state_file(resolved)
    if isinstance(path, str):
        return "# Move state refused\n\n" + path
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
    path = _state_file(resolved)
    if isinstance(path, str):
        return "# Move state refused\n\n" + path
    if not path.is_file():
        return (
            "# Move state\n\n"
            f"No `{STATE_FILENAME}` in {quote_untrusted(resolved)}. "
            "The ledger is optional and is written only after `confirm=yes`."
        )
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_STATE_BYTES + 1)
    except OSError:
        return "# Move state refused\n\nThe move-state file could not be read as JSON."
    if len(raw) > MAX_STATE_BYTES:
        return "# Move state refused\n\nThe move-state file is larger than 64 KB."
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "# Move state refused\n\nThe move-state file could not be read as JSON."
    if not isinstance(data, dict):
        return "# Move state refused\n\nThe move-state file is not a JSON object."
    masked = _mask_loaded(data)
    return (
        "# Move state\n\n"
        + UNTRUSTED_SCAN_BANNER
        + "\n\n"
        f"- File: `{STATE_FILENAME}`\n"
        f"- Root: {quote_untrusted(resolved)}\n\n"
        "```json\n"
        + json.dumps(masked, indent=2, ensure_ascii=True)
        + "\n```\n"
    )
