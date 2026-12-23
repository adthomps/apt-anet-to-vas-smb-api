"""Post-update enhancement checks from the review items 13-17."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tests.start_answers import SIM_START  # noqa: E402

from anet_vas_smb_mcp.config.schemas import CatalogEndpointsFile  # noqa: E402
from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import load_api_catalog, load_catalog_endpoints  # noqa: E402

TEMPLATE_NAMES = (
    "webhook_verifier",
    "anet_refund_only_guard",
    "cim_to_tms",
    "arb_to_subscriptions",
    "mle_middleware",
    "sandbox_smoke_script",
)

LANGUAGES = ("python", "javascript", "php", "csharp", "java")


class OverheadTests(unittest.TestCase):
    def test_list_tools_and_instructions_stay_under_budget(self) -> None:
        tools = asyncio.run(mcp.list_tools())
        payload = json.dumps([tool.model_dump(exclude_none=True) for tool in tools], ensure_ascii=True)
        self.assertLess(len(payload) + len(WORKFLOW_PROMPT), 30_000)


class TemplateTests(unittest.TestCase):
    def test_db_id_migration_needs_no_language_or_jwt(self) -> None:
        reply = MigrationToolHandler().get_code_template("db_id_migration")
        self.assertIn("db_id_migration", reply)
        self.assertIn("does not send a payment", reply)
        self.assertNotIn("JWT form", reply)

    def test_language_skeletons_pass_replacement_check(self) -> None:
        handler = MigrationToolHandler()
        checker = InventoryToolHandler()
        answers = json.dumps(SIM_START)
        source = json.dumps(
            [{"path": "checkout.html", "excerpt": "x_login x_fp_hash x_amount https://secure.authorize.net/gateway/transact.dll"}]
        )
        passing = (
            "POST https://apitest.visaacceptance.com/uc/v1/sessions "
            "allowedPaymentTypes clientVersion country locale "
            "targetOrigins https://checkout.example amount 1.00 "
            "encryptedRequest encryptedResponse RSA-OAEP-256 "
            "processingInformation.capture true AUTH_CAPTURE "
            "https://checkout.example/receipt https://checkout.example/cancel "
            "There is no dual run."
        )
        for name in TEMPLATE_NAMES:
            for language in LANGUAGES:
                reply = handler.get_code_template(
                    name, language=language, answers=answers, jwt_form="shared_secret"
                )
                fence = {
                    "python": "```python",
                    "javascript": "```javascript",
                    "php": "```php",
                    "csharp": "```csharp",
                    "java": "```java",
                }[language]
                self.assertIn(fence, reply, msg=f"{name} {language}")
                skeleton = reply.split(fence, 1)[1].split("```", 1)[0]
                files = json.dumps(
                    [
                        {"path": "session.js", "excerpt": passing},
                        {"path": f"{name}.txt", "excerpt": skeleton},
                    ]
                )
                checked = checker.check_replacement(
                    files=files, answers=answers, source_files=source, product="SIM"
                )
                self.assertIn("- Pass: `yes`", checked, msg=f"{name} {language}\n{checked}")
                self.assertNotIn("HTTP Signature", checked)
                self.assertNotIn("Leftover request-signature", checked)


class SkillCoverageTests(unittest.TestCase):
    def test_every_tool_is_named_in_skill_or_agent_allowlist(self) -> None:
        skill = (ROOT / "skills" / "anet-to-vas-smb-move" / "SKILL.md").read_text(encoding="utf-8")
        agents = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / ".claude" / "agents").glob("*.md"))
        tools = asyncio.run(mcp.list_tools())
        missing = [
            tool.name
            for tool in tools
            if f"`{tool.name}`" not in skill and tool.name not in skill and tool.name not in agents
        ]
        self.assertEqual(missing, [])

    def test_phase_prompts_are_documented(self) -> None:
        skill = (ROOT / "skills" / "anet-to-vas-smb-move" / "SKILL.md").read_text(encoding="utf-8")
        for name in (
            "assess_anet_repo",
            "plan_mle_2027_readiness",
            "audit_cutover_readiness",
            "triage_post_cutover_issue",
            "read_move_state",
            "save_move_state",
            "export_move_backlog",
        ):
            self.assertIn(name, skill)


class CatalogSchemaTests(unittest.TestCase):
    def test_bundled_catalogs_load(self) -> None:
        self.assertTrue(load_api_catalog()["apis"])
        self.assertTrue(load_catalog_endpoints()["endpoints"])

    def test_retired_live_path_is_rejected(self) -> None:
        with self.assertRaises(Exception):
            CatalogEndpointsFile.model_validate(
                {
                    "official_hubs": {},
                    "confirmed_on": "2026-12-17",
                    "endpoints": [
                        {
                            "id": "retired",
                            "title": "retired",
                            "method": "POST",
                            "path": "/tms/v1/paymentinstruments",
                        }
                    ],
                }
            )


if __name__ == "__main__":
    unittest.main()
