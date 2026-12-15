#!/usr/bin/env python3
"""Smoke-test blueprint/guidance tools on this checkout (no network / no secrets)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Editable install preferred; fall back to src on path.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.tools import BlueprintToolHandler, MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import load_api_catalog  # noqa: E402


def main() -> int:
    load_api_catalog.cache_clear()
    m = MigrationToolHandler()
    b = BlueprintToolHandler()
    results: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        results.append({"tool": name, "ok": ok, "detail": detail[:240]})
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}: {detail[:200]}")

    tool_names = sorted(mcp._tool_manager._tools.keys())  # noqa: SLF001
    check(
        "mcp_tool_registry",
        "list_blueprints" in tool_names and "get_product_mapping_table" in tool_names,
        f"registered={tool_names}",
    )

    table = m.get_product_mapping_table()
    check(
        "get_product_mapping_table",
        "SIM, DPM" in table
        and "Simple Checkout" in table
        and "Direct custom API REST" in table
        and "Relay Response" in table
        and "Silent Post" in table,
        table.splitlines()[0] + " … " + str(len(table)) + " chars",
    )

    for concept, expect, forbid in [
        ("SIM", "Unified Checkout", "Pay by Link"),
        ("DPM", "Flex", None),
        ("AIM", "custom", None),
        ("SOAP", "REST", None),
        ("Invoicing", "Invoicing", None),
        ("Simple Checkout", "Pay by Link", "Direct Post Method"),
        ("Relay Response", "Webhook", None),
        ("Silent Post", "Webhook", "Relay Response"),
    ]:
        out = m.map_anet_concept(concept)
        ok = expect.lower() in out.lower() and (
            forbid is None or forbid.lower() not in out.lower()
        )
        check(f"map_anet_concept:{concept}", ok, out[:180])

    blueprints = b.list_blueprints()
    check(
        "list_blueprints",
        "hosted_sim_dpm_to_uc_flex" in blueprints and "custom_aim_anet_api_to_rest" in blueprints,
        blueprints[:220],
    )

    bp = b.draft_integration_blueprint(
        style="hosted",
        environment="sandbox",
        auth_mode="both",
        focus="SIM",
        blueprint_id="hosted_sim_dpm_to_uc_flex",
    )
    check(
        "draft_integration_blueprint:sim_dpm",
        "Unified Checkout" in bp and "Locked product mappings" in bp,
        bp[:220],
    )

    bp2 = b.draft_integration_blueprint(
        style="custom",
        environment="cas",
        auth_mode="jwt",
        focus="AIM",
        blueprint_id="custom_aim_anet_api_to_rest",
    )
    check(
        "draft_integration_blueprint:aim",
        "custom API REST" in bp2 or "/pts/v2/payments" in bp2,
        bp2[:220],
    )

    sug = b.suggest_code_changes(
        style="hosted", auth_mode="both", focus="Simple Checkout", language="python"
    )
    check("suggest_code_changes:simple_checkout", "Pay by Link" in sug, sug[:220])

    failed = [r for r in results if not r["ok"]]
    print("---")
    print(json.dumps({"passed": len(results) - len(failed), "failed": len(failed), "results": results}, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
