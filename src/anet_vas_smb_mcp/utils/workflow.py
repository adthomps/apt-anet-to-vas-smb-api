"""Canonical assistant workflow for the Authorize.Net to VAS SMB move.

SKILL.md, WORKFLOW_PROMPT, README, guidance_catalog.json, skill gates, and the
map_anet_concept docstring all quote this order. Surfaces name the current tools.
"""

from __future__ import annotations

# Numbered steps the assistant follows. Lookup tools sit after the plan.
CANONICAL_STEPS: tuple[str, ...] = (
    "get_guidance_identity",
    "inventory_anet_integration",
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

# Catalog workflow lists the same tool names, plus the gather alias on step 2.
CATALOG_WORKFLOW: tuple[str, ...] = (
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

WORKFLOW_STEP_TEXT = """
1. `get_guidance_identity`. Quote the auth paragraph. Stop if gather-to-check tools are missing or the auth paragraph is stale.
2. `inventory_anet_integration` or `gather_anet_excerpts`. Keep the returned `scan_id`. Then `write_discovery_report` for the named audience.
3. If the product is unidentified, ask the questionnaire. Wait. Then `map_anet_concept`. Do not assume SIM.
4. Ask the open questions. Wait. Language and JWT form (`p12`, `shared_secret`, or `rest_sdk`) before coding. CIM/ARB needs `cim_arb_manual_move_ack`.
5. `draft_move_plan` with those answers and the same `scan_id` or excerpts.
6. Lookup tools the destination needs: `get_field_map`, `get_integration_flow`, `get_auth_guidance`, `get_environment_guide` (`topic=hosts` for the host inventory), `get_response_code_guide`, `get_catalog_endpoint`, `get_api_sample`. The developer proves Sandbox keys. This MCP makes no authenticated VAS call and never sends a payment.
7. `get_code_template` after required start answers. Hosted start uses `uc_session`.
8. `draft_integration_blueprint` and `suggest_code_changes`.
9. Optional dry-run `propose_file_writes`. `apply_file_writes` only after opt-in confirm.
10. `check_replacement` after the replacement is written.
11. `get_compile_test_commands` for host commands only.
12. `get_move_checklist` only before Production.
""".strip()
