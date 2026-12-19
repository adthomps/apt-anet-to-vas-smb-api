"""Error message templates returned to MCP clients."""

from __future__ import annotations

import json

from anet_vas_smb_mcp.utils.redact import advice_lines, mask_secrets


def missing_credentials(missing: list[str]) -> str:
    names = ", ".join(missing) if missing else "(unknown)"
    return (
        "### Credentials not configured\n\n"
        f"Missing environment variables: `{names}`.\n\n"
        "Set the missing names in the secret store this project already uses. "
        "Do not copy `.env.example` to `.env` unless that is the store already in use. "
        "MCP `env` in the client config is another option. "
        "Guidance tools work without credentials."
    )


def live_api_disabled() -> str:
    return (
        "### Live transaction execution is out of primary scope\n\n"
        "Per product decision, this MCP drafts blueprints and code-change suggestions. "
        "It does not execute live charges. Use official REST SDKs or `@visaacceptance/mcp` "
        "for live invoice/pay-by-link tools if needed."
    )


def unknown_topic(topic: str, available: list[str]) -> str:
    topic, masked_kinds = mask_secrets(str(topic))
    names = [str(item) for item in available]
    opts = ", ".join(f"`{item}`" for item in names)
    payload = json.dumps(
        {"unknown": topic, "available": names},
        separators=(",", ":"),
    )
    return (
        f"Unknown topic `{topic}`. Available: {opts}.\n\n"
        "```json\n"
        f"{payload}\n"
        "```"
        + "".join("\n\n" + line for line in advice_lines(masked_kinds))
    )
