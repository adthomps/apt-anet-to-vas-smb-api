"""Native MCP structured tool results.

Markdown stays in TextContent. Machine fields go in structuredContent.
``ANET_VAS_STRUCTURED=1`` still appends the fenced JSON block for one release.
This module does not send a payment.
"""

from __future__ import annotations

from typing import Any

from anet_vas_smb_mcp.utils.structured import (
    STRUCTURED_MARKER,
    STRUCTURED_VERSION,
    take_structured,
)

STRUCTURED_TOOLS = frozenset(
    {
        "gather_anet_excerpts",
        "inventory_anet_integration",
        "write_discovery_report",
        "draft_move_plan",
        "propose_file_writes",
        "apply_file_writes",
        "check_replacement",
    }
)


def tool_text(result: Any) -> str:
    """Return the markdown text from a string or a CallToolResult."""
    if isinstance(result, str):
        return result
    content = getattr(result, "content", None)
    if content:
        parts = []
        for block in content:
            text = getattr(block, "text", None)
            if text:
                parts.append(str(text))
        if parts:
            return "\n".join(parts)
    return str(result)


def as_call_tool_result(text: str, fields: dict[str, Any] | None = None) -> Any:
    payload = {STRUCTURED_MARKER: STRUCTURED_VERSION, "result": text}
    if fields:
        payload.update(fields)
    try:
        from mcp.types import CallToolResult, TextContent
    except ImportError:  # pragma: no cover
        return text
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent=payload,
    )


def maybe_structure(name: str, result: Any) -> Any:
    if name not in STRUCTURED_TOOLS:
        return result
    text = tool_text(result) if not isinstance(result, str) else result
    fields = take_structured()
    if fields is None:
        fields = {"kind": name}
    return as_call_tool_result(text, fields)
