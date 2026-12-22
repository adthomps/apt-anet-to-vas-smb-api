#!/usr/bin/env python3
"""Developer-run Sandbox credential check. Not an MCP tool.

Reads VAS_SMB_MERCHANT_ID, VAS_SMB_API_KEY_ID, and VAS_SMB_SECRET_KEY from the
developer environment. Requires --confirm yes. Sends one signed, read-only GET
to the Sandbox host. Never sends a payment. Never calls Production.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.config.settings import load_settings  # noqa: E402
from anet_vas_smb_mcp.services.sandbox_check import run_sandbox_check  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-run Sandbox JWT credential check. "
            "Not an MCP tool. Never sends a payment."
        )
    )
    parser.add_argument(
        "--confirm",
        default="",
        help='Must be "yes" to send one signed GET to the Sandbox host.',
    )
    parser.add_argument(
        "--environment",
        default="sandbox",
        help='Only "sandbox" is accepted. Production is refused.',
    )
    args = parser.parse_args(argv)
    print(run_sandbox_check(load_settings(), confirm=args.confirm, environment=args.environment))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
