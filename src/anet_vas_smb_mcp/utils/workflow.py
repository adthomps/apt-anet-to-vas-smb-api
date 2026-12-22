"""Canonical assistant workflow for the Authorize.Net to VAS SMB move.

SKILL.md, WORKFLOW_PROMPT, README, guidance_catalog.json, skill gates, and the
map_anet_concept docstring all quote this order. Older tool names stay aliases
for one release; surfaces name the current tools.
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
    "get_host_inventory",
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
    "get_host_inventory",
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
1. `get_guidance_identity`. Quote the auth paragraph. Refuse to start when gather-to-check tools are missing or the auth paragraph is stale. Connect one current `anet-vas-smb-mcp` server before gather.
2. `inventory_anet_integration` with source excerpts, or `gather_anet_excerpts` for a local path or public GitHub URL that feeds the same excerpt inventory path. Read the page, the server route, and the payment fields. When the user named no folder or repository, call `gather_anet_excerpts` with no source: it asks the user. Never guess a target. Then call `write_discovery_report` for the audience the user named (merchant_developer by default). When the inventory shows a platform plugin, open the platform-plugin reference.
3. When tools cannot identify the integration or solution, ask the questionnaire the inventory returned. Wait. Those answers are user claims, not code signals. Then call `map_anet_concept`, and `get_product_mapping_table` when the product set is unclear. Do not assume SIM while the product is unidentified.
4. Ask the open questions the inventory returned, and wait. Ask the needed-to-start group first. Language and JWT form (`p12`, `shared_secret`, or `rest_sdk`) must be answered before coding tools. Do not assume Python. When CIM or ARB is detected, require `cim_arb_manual_move_ack`. Offer the optional enhancements from `suggest_enhancements` and record which ones the merchant wants now, later, or not at all.
5. `draft_move_plan` with those answers. Work through every workstream section. A destination argument is not evidence when no source was passed and the product is unidentified.
6. Call lookup tools when the destination needs them: `get_field_map`, `get_integration_flow` for the locked destination on Sandbox, `get_auth_guidance` for the chosen JWT form, `get_host_inventory`, `get_response_code_guide`, `get_catalog_endpoint` for field detail and per-endpoint MLE, and `get_api_sample` for the destination sample. After Sandbox keys exist, the developer proves them with their own code, the official REST Client SDK, or `scripts/verify_sandbox_credentials.py --confirm yes`. This MCP makes no authenticated VAS call and never sends a payment.
7. `get_code_template` for the coding start only after the required start answers are known. A hosted or card-on-page start uses `uc_session`. A Flex lock uses `flex_session`. When JWT form is `rest_sdk`, use official REST Client SDK pointers from `get_auth_guidance`.
8. `draft_integration_blueprint` and `suggest_code_changes` with the same answers. Coding tools ask or refuse while required start answers stay open.
9. Optional `propose_file_writes` in dry-run after required answers. Never auto-write the merchant tree. `apply_file_writes` writes only after the developer opts in and confirms the listed files and root.
10. After the client writes the replacement, `check_replacement`. That check cannot pass while the CIM/ARB acknowledgment is unanswered.
11. `get_compile_test_commands` for host-run compile/test commands and expected outcomes only. This MCP does not run them and does not send a payment.
12. `get_move_checklist` only before Production. Pass `audience` merchant_owner or sales_engineer for the plain-language checklist.
""".strip()
