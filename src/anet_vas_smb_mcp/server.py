#!/usr/bin/env python3
"""ANET → VAS SMB MCP server (FastMCP / stdio).

Guidance/blueprint MCP: draft integration guides and code-change suggestions
for hosted + custom paths across sandbox/CAS and production. Auth guidance for
both JWT and HTTP Signature. Not a live transaction executor.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

from anet_vas_smb_mcp.tools import (
    BlueprintToolHandler,
    LiveApiToolHandler,
    MigrationToolHandler,
)
from anet_vas_smb_mcp.utils.constants import EnvNames, PathConstants
from anet_vas_smb_mcp.utils.path_utils import ensure_app_directories, get_logs_dir

logger = logging.getLogger(__name__)

BASE_DIR: Optional[Path] = None
LOGGING_ENABLED: bool = False

mcp = FastMCP("anet-vas-smb-mcp")
migration_handler = MigrationToolHandler()
blueprint_handler = BlueprintToolHandler()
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
    """Return an ANET → VAS SMB integration overview, environments, styles, and workflow.

    Use this first when drafting a migration or new VAS SMB integration blueprint.
    """
    return migration_handler.get_integration_overview()


@mcp.tool()
def list_vas_smb_apis(detailed: bool = False) -> str:
    """List Visa Acceptance SMB API product surfaces from the curated catalog.

    Args:
        detailed: When True, include key_endpoints for each API product.
    """
    return migration_handler.list_vas_smb_apis(detailed=detailed)


@mcp.tool()
def list_blueprints() -> str:
    """List curated integration blueprints (hosted + custom) as compact JSON.

    Call before `draft_integration_blueprint` when the user needs to pick a starting pattern.
    """
    return blueprint_handler.list_blueprints()


@mcp.tool()
def draft_integration_blueprint(
    style: str = "custom",
    environment: str = "sandbox",
    auth_mode: str = "jwt",
    focus: str = "payments",
    blueprint_id: str = "",
) -> str:
    """Draft a markdown blueprint/guide for modifying or building a VAS SMB integration.

    Covers hosted or custom style, sandbox/CAS or production, and JWT and/or HTTP Signature.
    Primary product tool — prefer this over live API calls.

    Args:
        style: hosted | custom
        environment: sandbox | cas | production | live (aliases supported)
        auth_mode: jwt | http_signature | both
        focus: payments | cim | arb | invoicing | tms | etc.
        blueprint_id: Optional curated id from list_blueprints
    """
    return blueprint_handler.draft_integration_blueprint(
        style=style,
        environment=environment,
        auth_mode=auth_mode,
        focus=focus,
        blueprint_id=blueprint_id,
    )


@mcp.tool()
def suggest_code_changes(
    style: str = "custom",
    auth_mode: str = "both",
    focus: str = "payments",
    language: str = "python",
    current_stack: str = "anet_xml",
) -> str:
    """Return concrete code-change suggestions for ANET → VAS SMB (what to change in the repo).

    Args:
        style: hosted | custom
        auth_mode: jwt | http_signature | both
        focus: Feature focus (payments, cim/tms, arb/subscriptions, …)
        language: python | node | …
        current_stack: Hint such as anet_xml, accept_js, cim, arb
    """
    return blueprint_handler.suggest_code_changes(
        style=style,
        auth_mode=auth_mode,
        focus=focus,
        language=language,
        current_stack=current_stack,
    )


@mcp.tool()
def get_environment_guide(environment: str = "overview") -> str:
    """Explain sandbox/CAS vs production hosts, keys, and cutover practices.

    Args:
        environment: overview | sandbox | cas | production | live
    """
    return blueprint_handler.get_environment_guide(environment=environment)


@mcp.tool()
def get_integration_style_guide(style: str = "overview") -> str:
    """Explain hosted vs custom integration styles and which APIs each typically uses.

    Args:
        style: overview | hosted | custom
    """
    return blueprint_handler.get_integration_style_guide(style=style)


@mcp.tool()
def get_product_mapping_table() -> str:
    """Return the locked ANET → VAS product mappings with decision depth.

    Destinations stay locked. Each path also returns when to pick UC vs Flex,
    when Webhooks are required, retired ANET pieces, replacements, JWT and
    HTTP Signature notes, sandbox/CAS vs production, hosted vs custom hints,
    and what not to duplicate (@visaacceptance/mcp).
    """
    return migration_handler.get_product_mapping_table()


@mcp.tool()
def map_anet_concept(anet_concept: str) -> str:
    """Map a legacy Authorize.Net concept to VAS, including pick rules and replacements.

    Locked destinations: SIM/DPM → UC or Flex; AIM/ANET API → custom REST;
    Relay Response → UC/Flex and/or Webhooks; Silent Post → Webhooks;
    Invoicing → Invoicing; Simple Checkout → Pay by Link.

    Args:
        anet_concept: Legacy ANET feature, API name, or keyword (e.g. SIM, Relay Response).
    """
    return migration_handler.map_anet_concept(anet_concept)


@mcp.tool()
def get_auth_guidance(mode: str = "overview") -> str:
    """Explain VAS SMB authentication for both JWT and HTTP Signature (plus OAuth/partner notes).

    Modes: overview | both | http_signature | jwt | oauth | partner_solution_key.

    Args:
        mode: Auth topic to explain (default overview includes both JWT and HTTP Signature).
    """
    return migration_handler.get_auth_guidance(mode=mode)


@mcp.tool()
def get_migration_checklist() -> str:
    """Return a practical ANET → VAS SMB migration checklist (sandbox then production)."""
    return migration_handler.get_migration_checklist()


@mcp.tool()
def get_code_template(template_type: str = "basic_payment", language: str = "python") -> str:
    """Return a placeholder code/template sketch (env names only — never invent secrets).

    Templates: basic_payment | http_signature_headers | jwt_auth | partner_solution_id | environment_switch.

    Args:
        template_type: Which template to return.
        language: python (default) or node/javascript where applicable.
    """
    return migration_handler.get_code_template(template_type=template_type, language=language)


@mcp.tool()
def check_credential_status() -> str:
    """Report whether VAS SMB credential env vars are present (names only; no secret values).

    Optional helper for blueprints that mention env wiring. Live charges remain out of scope.
    """
    return live_handler.check_credential_status()


@mcp.tool()
def ping_environment() -> str:
    """Credential presence helper only — does not call the network (guidance MCP)."""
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
            "anet-vas-smb-mcp — ANET → VAS SMB guidance/blueprint MCP\n\n"
            "Usage:\n"
            "  anet-vas-smb-mcp start [--data-dir PATH] [--enable-logging]\n"
            "  anet-vas-smb-mcp [--data-dir PATH] [--enable-logging]\n\n"
            "Env credentials (optional for guidance tools): see .env.example\n",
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
