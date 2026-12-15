---
name: anet-vas-smb-best-practices
description: Draft blueprints and code-change suggestions for Authorize.Net → Visa Acceptance Solutions SMB (hosted + custom, sandbox + production, JWT + HTTP Signature).
---

# ANET → VAS SMB best practices

## Product intent

Help draft **blueprints/guides** and **code-change suggestions**. Do not treat this MCP as a live charge executor.

## When to use

Migrating ANET, building a new VAS SMB integration, choosing hosted vs custom, wiring sandbox/CAS vs production, or comparing JWT vs HTTP Signature.

## Guidance

1. Start with `draft_integration_blueprint` (style, environment, auth_mode, focus).
2. Follow with `suggest_code_changes` for repo-level edits.
3. Support **both** auth modes in guidance; prefer JWT for greenfield; HTTP Signature OK for fast POC with a JWT migration plan.
4. Cover **sandbox/CAS and production** with separate keys and `VAS_SMB_RUN_ENVIRONMENT`.
5. Cover **hosted and custom** paths.
6. Never invent credentials; use env placeholders only.

## Related MCP tools

- `list_blueprints`, `draft_integration_blueprint`, `suggest_code_changes`
- `get_environment_guide`, `get_integration_style_guide`
- `map_anet_concept`, `get_auth_guidance`, `get_code_template`, `get_migration_checklist`
