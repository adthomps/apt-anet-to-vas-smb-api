"""Error message templates returned to MCP clients."""


def missing_credentials(missing: list[str]) -> str:
    names = ", ".join(missing) if missing else "(unknown)"
    return (
        "### Credentials not configured\n\n"
        f"Missing environment variables: `{names}`.\n\n"
        "Copy `.env.example` to `.env` (or set MCP `env` in your client config), "
        "fill sandbox values from Business Center → Settings → Integrations, "
        "then restart the MCP server. Docs/migration tools work without credentials."
    )


def live_api_disabled() -> str:
    return (
        "### Live transaction execution is out of primary scope\n\n"
        "Per product decision, this MCP drafts blueprints and code-change suggestions. "
        "It does not execute live charges. Use official REST SDKs or `@visaacceptance/mcp` "
        "for live invoice/pay-by-link tools if needed."
    )


def unknown_topic(topic: str, available: list[str]) -> str:
    opts = ", ".join(f"`{t}`" for t in available)
    return f"Unknown topic `{topic}`. Available: {opts}."
