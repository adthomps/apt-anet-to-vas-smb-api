"""Skill and identity gates for a connected anet-vas-smb-mcp server.

Refuse a migration start when gather-to-check tools are missing or the auth
paragraph is stale. One current server owns destination, claims, MLE, hosts,
and open questions.
"""

from __future__ import annotations

from anet_vas_smb_mcp.utils import destination as destination_lock

AUTH_PARAGRAPH = (
    "This guide uses JWT only. "
    "shared_secret is accepted as a JWT form. "
    "The three JWT forms stay available: P12 certificate, shared secret key pair, and REST Client SDK."
)

GATHER_TO_CHECK_TOOLS = (
    "get_guidance_identity",
    "inventory_anet_integration",
    "gather_anet_excerpts",
    "write_discovery_report",
    "map_anet_concept",
    "draft_move_plan",
    "get_field_map",
    "get_integration_flow",
    "get_auth_guidance",
    "get_environment_guide",
    "get_response_code_guide",
    "get_catalog_endpoint",
    "get_api_sample",
    "get_code_template",
    "draft_integration_blueprint",
    "suggest_code_changes",
    "propose_file_writes",
    "apply_file_writes",
    "check_replacement",
    "get_compile_test_commands",
    "get_move_checklist",
)

STALE_AUTH_MARKERS = (
    "september 2026",
    "http signature is fine",
    "http signature for a sandbox proof of concept",
    "sandbox proof of concept",
    "cas.visaacceptance.com",
)


def auth_paragraph_stale(text: str) -> bool:
    """True when the quoted auth paragraph is not the current JWT-only lock."""
    blob = " ".join(str(text or "").split()).lower()
    if not blob:
        return True
    if "jwt only" not in blob:
        return True
    if "http signature is fine" in blob or "use http signature" in blob:
        return True
    if "shared_secret" not in blob:
        return True
    for form in ("p12", "shared secret", "rest client sdk"):
        if form not in blob:
            return True
    return any(marker in blob for marker in STALE_AUTH_MARKERS)


_REGISTERED_TOOL_NAMES: list[str] = []
_REGISTRY_LOADER = None


def note_registered_tool(name: str) -> None:
    """Record a tool name from the server ``_tool`` decorator."""
    text = str(name or "").strip()
    if text and text not in _REGISTERED_TOOL_NAMES:
        _REGISTERED_TOOL_NAMES.append(text)


def set_registry_loader(loader) -> None:
    """Install a tools/server callback that can inspect the live MCP registry."""
    global _REGISTRY_LOADER
    _REGISTRY_LOADER = loader


def registered_tool_names() -> list[str]:
    """Return tool names recorded at registration. Empty means inspection failed."""
    if _REGISTERED_TOOL_NAMES:
        return sorted(_REGISTERED_TOOL_NAMES)
    if _REGISTRY_LOADER is None:
        return []
    try:
        names = _REGISTRY_LOADER() or []
    except Exception:
        return []
    return sorted(str(name) for name in names)


def missing_gather_to_check_tools(registered: list[str] | None = None) -> list[str]:
    if registered is not None:
        names = set(registered)
        if not names:
            return list(GATHER_TO_CHECK_TOOLS)
        return [name for name in GATHER_TO_CHECK_TOOLS if name not in names]
    names = set(registered_tool_names())
    if not names:
        return []
    return [name for name in GATHER_TO_CHECK_TOOLS if name not in names]


def start_refusal(
    auth: str = AUTH_PARAGRAPH,
    registered: list[str] | None = None,
) -> str:
    """Return a refuse-start reply, or empty when the current server may start."""
    missing = missing_gather_to_check_tools(registered)
    stale = auth_paragraph_stale(auth)
    if not missing and not stale:
        return ""
    lines = [
        "# Migration start refused",
        "",
        "Do not start gather, inventory, catalog, sample, or plan.",
        "Connect one current `anet-vas-smb-mcp` server before gather.",
        "",
    ]
    if stale:
        lines.extend(
            [
                "- Auth paragraph is stale.",
                f"- Quoted auth paragraph: {auth or '(missing)'}",
                "- The current paragraph says JWT only, "
                "`shared_secret` is a JWT form, and the three forms stay available.",
                "- Stop and reload `anet-vas-smb-mcp`. Do not continue into a replacement.",
                "",
            ]
        )
    if missing:
        lines.append("- Missing gather-to-check tools: " + ", ".join(f"`{name}`" for name in missing))
        lines.append("- A missing tool is not filled from memory, web search, or another demo.")
        lines.append("")
    lines.append("Official pages may be cited. Web search and another demo's auth method are not fallbacks.")
    return "\n".join(lines)


def identity_gate_lines(auth: str = AUTH_PARAGRAPH) -> list[str]:
    refusal = start_refusal(auth)
    missing = missing_gather_to_check_tools()
    stale = auth_paragraph_stale(auth)
    lines = [
        "- Connect one current `anet-vas-smb-mcp` server before gather.",
        "- This connected MCP owns destination, JWT claims, MLE, hosts, and open questions.",
        "- Official pages may be cited. Web search and another demo's auth method are not fallbacks.",
        "- Do not use an older demo's auth method as a template.",
        "- If two tool results disagree, stop and show both. Do not ask the user to resolve a lock.",
        "- Do not continue to catalog, sample, or plan until inventory is internally consistent.",
    ]
    if refusal:
        lines.append("- Migration start: `refused`.")
        if stale:
            lines.append("- Auth paragraph is stale. Stop and reload `anet-vas-smb-mcp`.")
        if missing:
            lines.append("- Missing gather-to-check tools: " + ", ".join(f"`{name}`" for name in missing))
    else:
        lines.append("- Migration start: `allowed`. Gather-to-check tools are present and the auth paragraph is current.")
    return lines


def conflict_stop_for_product(product: str) -> str:
    disagreements = destination_lock.destination_conflict(product)
    if not disagreements:
        return ""
    return destination_lock.conflict_reply(product, disagreements)


def hosted_catalog_conflict() -> str:
    """Refuse UC catalog or sample work when hosted destination surfaces disagree."""
    for product in sorted(destination_lock.HOSTED_UC_PRODUCTS):
        reply = conflict_stop_for_product(product)
        if reply:
            return reply
    return ""


def product_from_concept(concept: str) -> str:
    key = " ".join(str(concept or "").strip().lower().replace("_", " ").replace("-", " ").split())
    aliases = {
        "sim": "SIM",
        "dpm": "DPM",
        "sim and dpm": "SIM and DPM",
        "accept hosted": "Accept Hosted",
        "accept.js": "Accept.js",
        "acceptjs": "Accept.js",
        "accept ui": "Accept.js",
        "acceptui": "Accept.js",
        "accept customer": "Accept Customer",
        "arb": "ARB",
        "automatic recurring billing": "ARB",
        "aim": "AIM",
        "anet api": "ANET API",
        "anet api json": "ANET API",
        "anet api xml": "ANET API",
        "relay response": "Relay Response",
        "silent post": "Silent Post",
    }
    return aliases.get(key, "")
