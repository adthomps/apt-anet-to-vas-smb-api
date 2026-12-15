#!/usr/bin/env python3
"""ANET → VAS SMB MCP server (FastMCP / stdio).

Modeled on CyberSource Developer MCP patterns:
- FastMCP + @mcp.tool() with rich docstrings
- CLI: start | --data-dir | --enable-logging
- File-only logging (never corrupt stdio)
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

from anet_vas_smb_mcp.tools import LiveApiToolHandler, MigrationToolHandler
from anet_vas_smb_mcp.utils.constants import EnvNames, PathConstants
from anet_vas_smb_mcp.utils.path_utils import ensure_app_directories, get_logs_dir

logger = logging.getLogger(__name__)

BASE_DIR: Optional[Path] = None
LOGGING_ENABLED: bool = False

mcp = FastMCP("anet-vas-smb-mcp")
migration_handler = MigrationToolHandler()
live_handler = LiveApiToolHandler()


def _configure_logging(enabled: bool, base_dir: Optional[Path]) -> None:
    """Logging must not write to stdout (MCP stdio transport)."""
    root = logging.getLogger()
    root.handlers.clear()
    if not enabled:
        root.addHandler(logging.NullHandler())
        root.setLevel(logging.CRITICAL)
        return
    ensure_app_directories(base_dir)
    log_path = get_logs_dir(base_dir) / PathConstants.LOG_FILE_NAME
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logger.info("Logging enabled at %s", log_path)


@mcp.tool()
def get_integration_overview() -> str:
    """Return an ANET → VAS SMB integration overview, deadlines, docs links, and security notes.

    Use this first when the user asks how to migrate from Authorize.Net to Visa Acceptance
    Solutions for SMB, or wants a high-level platform briefing.
    """
    return migration_handler.get_integration_overview()


@mcp.tool()
def list_vas_smb_apis(detailed: bool = False) -> str:
    """List Visa Acceptance SMB API product surfaces from the bundled catalog.

    Call this to discover Payments, Invoicing, Pay by Link, TMS, TSS, Boarding, RBS, etc.
    Set detailed=True for endpoint lists; default returns compact JSON for token efficiency.

    Args:
        detailed: When True, include key_endpoints for each API product.
    """
    return migration_handler.list_vas_smb_apis(detailed=detailed)


@mcp.tool()
def map_anet_concept(anet_concept: str) -> str:
    """Map a legacy Authorize.Net concept to the VAS SMB REST equivalent.

    Examples of anet_concept: AIM, CIM, ARB, Accept.js, Transaction Key, reporting.
    Prefer this before writing migration code so the assistant targets the correct REST family.

    Args:
        anet_concept: Legacy ANET feature, API name, or keyword to map.
    """
    return migration_handler.map_anet_concept(anet_concept)


@mcp.tool()
def get_auth_guidance(mode: str = "overview") -> str:
    """Explain VAS SMB authentication options and migration deadlines.

    Modes: overview | http_signature | jwt | oauth | partner_solution_key.
    For new integrations, prefer jwt. HTTP Signature must move to JWT by September 2026.

    Args:
        mode: Auth topic to explain (default overview).
    """
    return migration_handler.get_auth_guidance(mode=mode)


@mcp.tool()
def get_migration_checklist() -> str:
    """Return a practical ANET → VAS SMB migration checklist for merchants and partners."""
    return migration_handler.get_migration_checklist()


@mcp.tool()
def get_code_template(template_type: str = "basic_payment", language: str = "python") -> str:
    """Return a placeholder code/template sketch for common ANET → VAS integration patterns.

    Templates: basic_payment | http_signature_headers | partner_solution_id.
    Sketches use env var names only — never invent or embed secret values.

    Args:
        template_type: Which template to return.
        language: python (default) or node/javascript for basic_payment.
    """
    return migration_handler.get_code_template(template_type=template_type, language=language)


@mcp.tool()
def check_credential_status() -> str:
    """Report whether VAS SMB credential env vars are present (names only; no secret values).

    Docs/migration tools work without credentials. Live network tools remain disabled
    until credentials are set and Adam enables live calling.
    """
    return live_handler.check_credential_status()


@mcp.tool()
def ping_environment() -> str:
    """Scaffold for an authenticated environment ping.

    Currently reports credential presence only and does not call the network.
    """
    return live_handler.ping_environment()


def start_server() -> None:
    ensure_app_directories(BASE_DIR)
    _configure_logging(LOGGING_ENABLED, BASE_DIR)
    logger.info("Starting anet-vas-smb-mcp (stdio)")
    mcp.run()


def main(argv: list[str] | None = None) -> None:
    global BASE_DIR, LOGGING_ENABLED
    args = list(sys.argv[1:] if argv is None else argv)

    if "--help" in args or "-h" in args:
        print(
            "anet-vas-smb-mcp — ANET → VAS SMB Integration/API MCP\n\n"
            "Usage:\n"
            "  anet-vas-smb-mcp start [--data-dir PATH] [--enable-logging]\n"
            "  anet-vas-smb-mcp [--data-dir PATH] [--enable-logging]\n\n"
            "Env credentials (optional for docs tools): see .env.example\n",
            file=sys.stderr,
        )
        return

    if args and args[0] == "start":
        args = args[1:]

    i = 0
    while i < len(args):
        if args[i] == "--data-dir" and i + 1 < len(args):
            BASE_DIR = Path(args[i + 1]).expanduser().resolve()
            i += 2
            continue
        if args[i] == "--enable-logging":
            LOGGING_ENABLED = True
            i += 1
            continue
        print(f"Unknown argument: {args[i]}", file=sys.stderr)
        sys.exit(2)

    if os.getenv(EnvNames.ENABLE_LOGGING, "").strip().lower() in {"1", "true", "yes"}:
        LOGGING_ENABLED = True

    start_server()


if __name__ == "__main__":
    main()
