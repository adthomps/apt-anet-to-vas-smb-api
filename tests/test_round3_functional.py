"""Round-3 functional regressions: schema discoverability, JWT-only enums, templates."""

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

from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.server import get_auth_guidance, mcp  # noqa: E402
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.move_templates import webhook_verifier_template  # noqa: E402
from anet_vas_smb_mcp.utils.tool_result import tool_text  # noqa: E402

TEMPLATE_NAMES = (
    "webhook_verifier",
    "anet_refund_only_guard",
    "cim_to_tms",
    "arb_to_subscriptions",
    "mle_middleware",
    "sandbox_smoke_script",
)


def _schema_blob(tool) -> str:
    return json.dumps(tool.inputSchema, ensure_ascii=True)


class SchemaDiscoverabilityTests(unittest.TestCase):
    def test_routing_parameters_list_valid_options(self) -> None:
        tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
        payload = json.dumps(
            [tool.model_dump(exclude_none=True) for tool in tools.values()],
            ensure_ascii=True,
        )
        self.assertLess(len(payload) + len(WORKFLOW_PROMPT), 30_000)
        expected = {
            "get_code_template": ("template_type", "uc_session"),
            "get_integration_flow": ("flow", "uc_capture_complete"),
            "get_api_sample": ("sample_id", "payment_sale"),
            "write_discovery_report": ("audience", "merchant_owner"),
            "troubleshoot_integration": ("symptom", "wrong_host"),
            "save_move_state": ("confirm", "yes"),
            "export_move_backlog": ("format", "csv"),
        }
        for name, (param, token) in expected.items():
            schema = tools[name].inputSchema["properties"][param]
            blob = json.dumps(schema, ensure_ascii=True)
            self.assertIn(token, blob, msg=f"{name}.{param}")

    def test_forbidden_auth_and_guide_topics_stay_out_of_payment_schemas(self) -> None:
        tools = asyncio.run(mcp.list_tools())
        for tool in tools:
            blob = _schema_blob(tool)
            self.assertNotIn("http_signature", blob, msg=tool.name)
            self.assertNotIn('"oauth"', blob, msg=tool.name)
            if tool.name in {"get_api_sample", "get_integration_flow", "inspect_jwt_structure"}:
                self.assertNotIn("anet_sandbox", blob, msg=tool.name)
                self.assertNotIn('"hosts"', blob, msg=tool.name)
        refused_sig = tool_text(get_auth_guidance(mode="http_signature")).lower()
        refused_oauth = tool_text(get_auth_guidance(mode="oauth")).lower()
        self.assertIn("jwt", refused_sig)
        self.assertTrue("not supported" in refused_sig or "jwt only" in refused_sig)
        self.assertTrue("oauth" in refused_oauth or "jwt" in refused_oauth)


class TemplateSafetyTests(unittest.TestCase):
    def test_webhook_skeletons_fail_closed_and_scope_secrets(self) -> None:
        handler = MigrationToolHandler()
        answers = json.dumps(SIM_START)
        for language in ("python", "javascript", "php", "csharp", "java", "ruby", "go"):
            reply = handler.get_code_template(
                "webhook_verifier",
                language=language,
                answers=answers,
                jwt_form="shared_secret",
            )
            self.assertNotIn("accepted: true", reply)
            self.assertNotIn("accepted => true", reply)
            self.assertNotIn("accepted = true", reply)
            self.assertIn("Verify v-c-signature HMAC and replay window before accepting", reply)
        php = webhook_verifier_template("php").split("```php", 1)[1]
        csharp = webhook_verifier_template("csharp").split("```csharp", 1)[1]
        java = webhook_verifier_template("java").split("```java", 1)[1]
        self.assertIn("function handle_webhook", php)
        self.assertLess(php.index("function handle_webhook"), php.index("VAS_SMB_WEBHOOK_SECRET"))
        self.assertLess(csharp.index("HandleWebhook"), csharp.index("VAS_SMB_WEBHOOK_SECRET"))
        self.assertLess(java.index("handleWebhook"), java.index("VAS_SMB_WEBHOOK_SECRET"))

    def test_language_aliases_and_unknown_language(self) -> None:
        handler = MigrationToolHandler()
        answers = json.dumps(SIM_START)
        node = handler.get_code_template(
            "webhook_verifier", language="node", answers=answers, jwt_form="shared_secret"
        )
        dotnet = handler.get_code_template(
            "webhook_verifier", language="dotnet", answers=answers, jwt_form="shared_secret"
        )
        elixir = handler.get_code_template(
            "webhook_verifier", language="elixir", answers=answers, jwt_form="shared_secret"
        )
        self.assertIn("```javascript", node)
        self.assertNotIn("```python", node)
        self.assertIn("```csharp", dotnet)
        self.assertNotIn("```python", elixir)
        self.assertIn("Do not default to Python", elixir)
        for name in TEMPLATE_NAMES:
            ruby = handler.get_code_template(
                name, language="ruby", answers=answers, jwt_form="shared_secret"
            )
            self.assertIn("```ruby", ruby, msg=name)
