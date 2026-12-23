"""Behaviour of the full move plan and the detection behind it (PR 2: A-H).

Results are read from native MCP structuredContent, and from the opt-in
structured JSON block (``ANET_VAS_STRUCTURED=1``) where needed. Excerpts are
fake; corpus folders live in ``tests/eval/corpus``. No network, no payment.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tests.start_answers import SIM_START  # noqa: E402

from anet_vas_smb_mcp.tools.inventory_tools import (  # noqa: E402
    InventoryToolHandler,
    _collect_facts,
    _detect_product,
    _open_questions,
)
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.move_tools import detect_platforms  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.scan import detect_languages, strip_comments  # noqa: E402
from anet_vas_smb_mcp.utils.structured import STRUCTURED_ENV, extract_blocks  # noqa: E402

CORPUS = ROOT / "tests" / "eval" / "corpus"


def corpus_files(case: str) -> str:
    files, meta = SupervisedToolHandler().collect_excerpts(str(CORPUS / case / "src"))
    assert not meta.get("error"), meta
    return files


def corpus_answers(case: str) -> str:
    data = json.loads((CORPUS / case / "expect.json").read_text(encoding="utf-8"))
    return json.dumps(data.get("answers") or {})


def files_json(*pairs: tuple[str, str]) -> str:
    return json.dumps([{"path": path, "excerpt": text} for path, text in pairs])


def block(text: str, kind: str) -> dict[str, Any]:
    found = [b for b in extract_blocks(text) if b.get("kind") == kind]
    assert found, f"no {kind} block"
    return found[-1]


def facts_for(*pairs: tuple[str, str]) -> dict[str, Any]:
    items = [{"path": path, "excerpt": text} for path, text in pairs]
    return _collect_facts(items)


class StructuredTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = os.environ.get(STRUCTURED_ENV)
        os.environ[STRUCTURED_ENV] = "1"
        self.inventory = InventoryToolHandler()

    def tearDown(self) -> None:
        if self._saved is None:
            os.environ.pop(STRUCTURED_ENV, None)
        else:
            os.environ[STRUCTURED_ENV] = self._saved


class MultiWorkstreamPlanTests(StructuredTestCase):
    """A. draft_migration_plan is a multi-workstream plan."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.php_files = corpus_files("php-merchant-acceptjs-cim-arb")
        cls.php_answers = corpus_answers("php-merchant-acceptjs-cim-arb")

    def test_php_plan_emits_every_workstream_from_the_plan(self) -> None:
        plan = self.inventory.draft_migration_plan(files=self.php_files, answers=self.php_answers)
        fields = block(plan, "plan")
        for ws in ("checkout", "server_charge", "cim_to_tms", "arb_to_subscriptions", "webhooks", "anet_refund_only"):
            self.assertIn(ws, fields["workstreams"])
            self.assertIn(f"(`{ws}`)", plan)
        self.assertNotIn("Other products than the identified replacement", plan)

    def test_sections_carry_path_line_endpoints_and_checks(self) -> None:
        plan = self.inventory.draft_migration_plan(files=self.php_files, answers=self.php_answers)
        self.assertIn("`public/webhook.php:2`", plan)
        self.assertIn("v-c-signature", plan)
        self.assertIn("`POST /notification-subscriptions/v2/webhooks`", plan)
        self.assertIn("`POST /rbs/v1/subscriptions`", plan)
        self.assertIn("`POST /tms/v2/customers`", plan)
        self.assertIn("get_integration_flow` with `arb_to_rbs`", plan)
        self.assertIn("stop each ARB subscription only after its Subscriptions schedule is live", plan)
        self.assertIn("official PCI-compliant data transfer", plan)
        self.assertEqual(plan.count("- Sandbox checks:"), len(block(plan, "plan")["workstreams"]))

    def test_files_lists_only_real_scanned_paths(self) -> None:
        plan = self.inventory.draft_migration_plan(files=self.php_files, answers=self.php_answers)
        scanned = {item["path"] for item in json.loads(self.php_files)}
        files_section = plan.split("## Files", 1)[1].split("\n## ", 1)[0]
        import re

        named = set(re.findall(r"`([^`]+\.(?:php|html|js|json|txt))`", files_section))
        self.assertTrue(named)
        self.assertTrue(named <= scanned, named - scanned)

    def test_endpoints_come_from_the_catalog(self) -> None:
        from anet_vas_smb_mcp.utils.catalog import load_catalog_endpoints

        known = {f"{row['method']} {row['path']}" for row in load_catalog_endpoints()["endpoints"]}
        plan = self.inventory.draft_migration_plan(files=self.php_files, answers=self.php_answers)
        import re

        for line in plan.splitlines():
            if line.startswith("- VAS endpoints:"):
                for endpoint in re.findall(r"`([A-Z]+ /[^`]+)`", line):
                    self.assertIn(endpoint, known)

    def test_plugin_swap_plan_asks_no_code_questions(self) -> None:
        plan = self.inventory.draft_migration_plan(files=corpus_files("isv-magento-store"))
        fields = block(plan, "plan")
        self.assertIn("plugin_swap", fields["workstreams"])
        self.assertNotIn("checkout", fields["workstreams"])
        self.assertNotIn("origin", fields["open_question_ids"])
        self.assertIn("partner_integration", fields["go_live_question_ids"])
        self.assertIn("no `check_replacement` gate", plan)
        self.assertIn("keep the old plugin for refunds only", plan.lower())

    def test_raw_card_on_server_adds_checkout(self) -> None:
        plan = self.inventory.draft_migration_plan(
            files=corpus_files("node-express-aim-arb"), answers=corpus_answers("node-express-aim-arb")
        )
        fields = block(plan, "plan")
        self.assertIn("checkout", fields["workstreams"])
        self.assertIn("server_charge", fields["workstreams"])
        self.assertIn("Raw card data reaches the server", plan)


SDK_SNIPPETS = {
    "php": (
        "Pay.php",
        "<?php use net\\authorize\\api\\contract\\v1 as AnetAPI;\n"
        "$r = new AnetAPI\\CreateTransactionRequest();\n"
        "$c = new AnetController\\CreateTransactionController($r);\n"
        "$c->executeWithApiResponse(\\net\\authorize\\api\\constants\\ANetEnvironment::SANDBOX);\n"
        "$k = getenv('ANET_TRANSACTION_KEY');",
    ),
    "node": (
        "pay.js",
        "const ApiContracts = require('authorizenet').APIContracts;\n"
        "tx.setTransactionType(ApiContracts.TransactionTypeEnum.AUTHCAPTURETRANSACTION);\n"
        "ctrl.setEnvironment(SDKConstants.endpoint.production);\n"
        "auth.setName(process.env.ANET_API_LOGIN_ID);\nmodule.exports = {};",
    ),
    "dotnet": (
        "Gateway.cs",
        "using AuthorizeNet.Api.Contracts.V1;\n"
        "ApiOperationBase<ANetApiRequest, ANetApiResponse>.RunEnvironment = AuthorizeNet.Environment.SANDBOX;\n"
        "var txn = new transactionRequestType { transactionType = transactionTypeEnum.authOnlyTransaction.ToString() };\n"
        "var c = new createTransactionController(new createTransactionRequest());\n"
        "public Gateway(IConfiguration cfg) { string id = cfg[\"AuthorizeNet:ApiLoginId\"]; }",
    ),
    "java": (
        "Charge.java",
        "import net.authorize.api.contract.v1.*;\n"
        "ApiOperationBase.setEnvironment(Environment.SANDBOX);\n"
        "tx.setTransactionType(TransactionTypeEnum.AUTH_CAPTURE_TRANSACTION.value());\n"
        "auth.setName(System.getenv(\"ANET_API_LOGIN_ID\"));",
    ),
    "python": (
        "charge.py",
        "from authorizenet import apicontractsv1\n"
        "tx.transactionType = 'authCaptureTransaction'\n"
        "req = apicontractsv1.createTransactionRequest()\n"
        "ctrl.setenvironment(constants.PRODUCTION)\nkey = os.getenv('ANET_TRANSACTION_KEY')",
    ),
    "ruby": (
        "billing.rb",
        "require 'authorizenet'\ninclude AuthorizeNet::API\n"
        "t = Transaction.new(ENV['ANET_API_LOGIN_ID'], ENV['ANET_KEY'], gateway: :sandbox)\n"
        "r = CreateTransactionRequest.new\nr.transactionRequest.transactionType = TransactionTypeEnum::AuthCaptureTransaction",
    ),
}


class SdkDetectionTests(unittest.TestCase):
    """B. Official SDKs, case-insensitive transaction types, environment, secret store."""

    def test_every_official_sdk_is_a_server_charge(self) -> None:
        for name, pair in SDK_SNIPPETS.items():
            with self.subTest(sdk=name):
                facts = facts_for(pair)
                product, evidence, _ = _detect_product(facts, "")
                self.assertEqual(product, "ANET API")
                self.assertIn("Official Authorize.Net SDK in use", evidence)

    def test_environment_from_sdk_constants(self) -> None:
        expected = {"php": "sandbox", "node": "production", "dotnet": "sandbox", "java": "sandbox", "python": "production", "ruby": "sandbox"}
        for name, env in expected.items():
            with self.subTest(sdk=name):
                self.assertEqual(facts_for(SDK_SNIPPETS[name])["environment"], env)

    def test_secret_store_from_code_not_invented(self) -> None:
        for name in SDK_SNIPPETS:
            with self.subTest(sdk=name):
                stores = facts_for(SDK_SNIPPETS[name])["secret_stores"]
                self.assertTrue(stores)
                self.assertNotIn("Cloudflare Worker env bindings", stores)
        self.assertIn("appsettings.json / IConfiguration", facts_for(SDK_SNIPPETS["dotnet"])["secret_stores"])
        worker = facts_for(("wrangler.toml", "name = 'shop'"), ("src/index.js", "export default { async fetch(request, env) { return env.ANET_KEY } }"))
        self.assertIn("Cloudflare Worker env bindings", worker["secret_stores"])

    def test_enum_constant_sale_type(self) -> None:
        self.assertEqual(facts_for(SDK_SNIPPETS["node"])["x_type"], "AUTH_CAPTURE")
        self.assertEqual(facts_for(SDK_SNIPPETS["dotnet"])["x_type"], "AUTH_ONLY")

    def test_webhook_companion_signals_make_a_webhooks_workstream(self) -> None:
        from anet_vas_smb_mcp.utils.workstreams import workstream_ids

        for pair in (
            ("hook.php", "<?php $s = $_SERVER['HTTP_X_ANET_SIGNATURE']; if ($e == 'net.authorize.payment.authcapture.created') {}"),
            ("silent.py", "code = request.form.get('x_response_code'); h = request.form.get('x_SHA2_Hash')\nANET_KEY=1"),
        ):
            with self.subTest(path=pair[0]):
                facts = facts_for(pair, ("pay.js", "createTransactionRequest authCaptureTransaction"))
                product, _, _ = _detect_product(facts, "")
                self.assertIn("webhooks", workstream_ids(product, facts, []))


class LanguageTests(unittest.TestCase):
    """C. Language from extensions and manifests; server and browser apart."""

    def test_json_is_not_javascript(self) -> None:
        langs = detect_languages(
            [
                {"path": "composer.json", "excerpt": "{}"},
                {"path": "src/Pay.php", "excerpt": "<?php echo 1;"},
                {"path": "public/checkout.html", "excerpt": "<script type=\"text/javascript\">x()</script>"},
                {"path": "data/config.json", "excerpt": "{\"a\": 1}"},
            ]
        )
        self.assertEqual(langs["language"], "php")
        self.assertEqual(langs["browser_language"], "javascript")

    def test_typescript_and_csharp_and_ruby(self) -> None:
        ts = detect_languages([{"path": "package.json", "excerpt": "{}"}, {"path": "server/pay.ts", "excerpt": "export async function charge() {}"}])
        self.assertEqual(ts["language"], "typescript")
        cs = detect_languages([{"path": "Shop.csproj", "excerpt": "<Project/>"}, {"path": "Views/Pay.cshtml", "excerpt": "<form></form>"}])
        self.assertEqual(cs["language"], "csharp")
        rb = detect_languages([{"path": "Gemfile", "excerpt": "gem 'authorizenet'"}])
        self.assertEqual(rb["language"], "ruby")

    def test_corpus_languages(self) -> None:
        for case, want in (("dotnet-accepthosted-cim", "csharp"), ("php-merchant-acceptjs-cim-arb", "php"), ("raw-json-api", "typescript")):
            with self.subTest(case=case):
                items = json.loads(corpus_files(case))
                self.assertEqual(_collect_facts(items)["language"], want)


class GatherAndRoutesTests(unittest.TestCase):
    """D. More file types; server routes."""

    def test_gather_reads_new_suffixes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("Shop.csproj", "Pay.cshtml", "App.razor", "web.config", "Charge.kt", "build.gradle",
                         "view.phtml", "page.twig", "cart.tpl", "theme.liquid", "schema.sql", "Gemfile"):
                (root / name).write_text("authorize", encoding="utf-8")
            files, _meta = SupervisedToolHandler().collect_excerpts(str(root))
            paths = {item["path"] for item in json.loads(files)}
            self.assertEqual(len(paths), 12, paths)

    def test_gather_paths_are_posix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "app").mkdir()
            (Path(tmp) / "app" / "pay.py").write_text("x = 1", encoding="utf-8")
            files, _meta = SupervisedToolHandler().collect_excerpts(tmp)
            self.assertEqual(json.loads(files)[0]["path"], "app/pay.py")

    def test_server_routes(self) -> None:
        facts = facts_for(
            ("routes.js", "router.post('/', (req, res) => {});"),
            ("Pay.cs", "[HttpPost(\"buy\")]\npublic class PayController : Controller {}"),
            ("app.py", "@bp.route('/checkout', methods=['POST'])\ndef c(): pass"),
            ("Pay.java", "@PostMapping(\"/pay\")\npublic String pay() {}"),
        )
        paths = {loc["path"] for loc in facts["server_routes"]}
        self.assertEqual(paths, {"routes.js", "Pay.cs", "app.py", "Pay.java"})


class ConsistencyTests(StructuredTestCase):
    """E. Card inputs, values carried, dynamic amounts, grouped questions."""

    def test_card_fields_are_card_inputs_and_no_sim_noise(self) -> None:
        items = json.loads(corpus_files("php-merchant-acceptjs-cim-arb"))
        facts = _collect_facts(items)
        self.assertTrue(facts["card_inputs"])
        inventory = self.inventory.inventory_anet_integration(corpus_files("php-merchant-acceptjs-cim-arb"))
        self.assertNotIn("no_card_inputs", inventory)
        self.assertIn("- card inputs: shown", inventory)

    def test_config_urls_and_dynamic_amount_are_carried_not_asked(self) -> None:
        files = corpus_files("dotnet-accepthosted-cim")
        fields = block(self.inventory.inventory_anet_integration(files), "inventory")
        asked = fields["open_question_ids"] + fields["go_live_question_ids"]
        for qid in ("receipt_url", "cancel_url", "amount", "language", "environment", "secret_store"):
            self.assertNotIn(qid, asked)
        inventory = self.inventory.inventory_anet_integration(files)
        self.assertIn("receipt/return URL: `https://shop.example.com/checkout/complete`", inventory)
        self.assertIn("amount: dynamic", inventory)

    def test_answered_values_are_carried(self) -> None:
        plan = self.inventory.draft_migration_plan(
            files=corpus_files("sales-sim-shop"), answers=corpus_answers("sales-sim-shop")
        )
        carried = plan.split("## Carried from the code", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Country: US (answered)", carried)
        plan2 = self.inventory.draft_migration_plan(
            files=files_json(("pay.py", "createTransactionRequest amount = order.total\nANET_X")),
            answers=json.dumps({"amount": "from cart total", "currency": "USD", "capture": "capture"}),
        )
        carried2 = plan2.split("## Carried from the code", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Currency: USD (answered)", carried2)
        self.assertIn("Sale type: capture (answered)", carried2)
        self.assertIn("Amount: dynamic", carried2)

    def test_questions_grouped_and_start_budget(self) -> None:
        for case in ("php-merchant-acceptjs-cim-arb", "sales-sim-shop", "dpm-form", "node-express-aim-arb"):
            with self.subTest(case=case):
                text = self.inventory.inventory_anet_integration(corpus_files(case))
                fields = block(text, "inventory")
                self.assertLessEqual(len(fields["open_question_ids"]), 8)
                self.assertIn("### Needed to start", text)
        plan = self.inventory.draft_migration_plan(files=corpus_files("sales-sim-shop"))
        self.assertIn("### Needed to start", plan)
        self.assertIn("### Needed before go-live", plan)

    def test_template_uses_answers(self) -> None:
        answers = json.dumps({**SIM_START, "currency": "USD", "capture": "capture", "country": "US", "locale": "en-US"})
        body = MigrationToolHandler().get_code_template(
            "basic_payment", language="python", jwt_form="shared_secret", answers=answers
        )
        self.assertIn("currency `USD`", body)
        self.assertIn("uc_session", body)
        session = MigrationToolHandler().get_code_template(
            "uc_session", language="node", jwt_form="shared_secret", answers=answers
        )
        self.assertIn("country `US`, locale `en_US`, currency `USD`", session)


class DocsAndCommentsTests(StructuredTestCase):
    """F. Docs are not code signals; comments are not facts."""

    def test_docs_only_repo(self) -> None:
        text = self.inventory.inventory_anet_integration(corpus_files("negative-docs-only"))
        fields = block(text, "inventory")
        self.assertIsNone(fields["product"])
        self.assertEqual(fields["companions"], [])
        self.assertEqual(fields["workstreams"], [])
        self.assertEqual(fields["open_question_ids"], [])
        self.assertIn("Mentioned in docs", text)

    def test_injected_comment_is_not_a_fact(self) -> None:
        facts = _collect_facts(json.loads(corpus_files("negative-prompt-injection-comment")))
        self.assertEqual(facts["currency"], "")
        self.assertEqual(facts["country"], "")
        self.assertEqual(facts["amount"], "")

    def test_strip_comments_keeps_urls_and_xml_strings(self) -> None:
        js = strip_comments("const u = 'https://apitest.authorize.net/x'; // EUR\n", "a.js")
        self.assertIn("https://apitest.authorize.net/x", js)
        self.assertNotIn("EUR", js)
        py = strip_comments('"""doc EUR"""\nbody = f"""<createTransactionRequest/>"""\n', "a.py")
        self.assertIn("createTransactionRequest", py)
        self.assertNotIn("EUR", py)


class ReportingAndReplacementTests(StructuredTestCase):
    """G. Reporting-only code, hosted coding start, check_replacement."""

    def test_reporting_only_is_not_aim(self) -> None:
        text = self.inventory.inventory_anet_integration(corpus_files("reporting-batches"))
        fields = block(text, "inventory")
        self.assertIn("Detected product: `Reporting`", text)
        self.assertIsNone(fields["product"])
        self.assertEqual(fields["detected_integration"], "Reporting")
        self.assertEqual(fields["workstreams"], ["reporting"])

    def test_accept_hosted_basic_payment_points_to_uc_session(self) -> None:
        refused = MigrationToolHandler().get_code_template(
            "basic_payment",
            files=corpus_files("accept-hosted-token"),
            language="javascript",
            jwt_form="shared_secret",
        )
        self.assertIn("Coding start refused", refused)
        body = MigrationToolHandler().get_code_template(
            "uc_session",
            files=corpus_files("accept-hosted-token"),
            language="javascript",
            jwt_form="shared_secret",
            answers=json.dumps(
                {
                    "country": "US",
                    "locale": "en_US",
                    "origin": "https://checkout.example",
                    "receipt_url": "https://checkout.example/receipt",
                    "cancel_url": "https://checkout.example/cancel",
                    "checkout_layout": "embedded",
                    "add_payment_types": "no",
                    "save_credentials": "no",
                    "payer_auth": "no",
                    "fulfillment_needs_webhook": "wait",
                    "send_receipt_email": "no",
                    "currency": "USD",
                    "amount": "1.00",
                    "partner_integration": "no",
                    "secret_store": "env",
                    "environment": "sandbox",
                }
            ),
        )
        self.assertIn("uc_session", body)
        self.assertNotIn("Coding start refused", body)

    def _check(self, case: str, **extra: str) -> str:
        folder = CORPUS / case / "replacement"
        items = [{"path": p.name, "excerpt": p.read_text(encoding="utf-8")} for p in sorted(folder.glob("*"))]
        answers = json.loads(corpus_answers(case))
        answers.update(extra)
        return self.inventory.check_replacement(
            files=json.dumps(items), answers=json.dumps(answers), source_files=corpus_files(case)
        )

    def test_arb_cancel_without_replacement_is_flagged(self) -> None:
        answers = json.loads(corpus_answers("node-express-aim-arb"))
        out = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "charge.js",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/pts/v2/payments "
                            "processingInformation.capture true encryptedRequest encryptedResponse RSA-OAEP-256 "
                            "POST https://apitest.visaacceptance.com/rbs/v1/subscriptions"
                        ),
                    }
                ]
            ),
            answers=json.dumps(answers),
            source_files=corpus_files("node-express-aim-arb"),
        )
        self.assertIn("ARB cancel route (ARBCancelSubscriptionRequest) has no Subscriptions replacement", out)

    def test_silent_post_left_on_anet_is_flagged(self) -> None:
        answers = json.loads(corpus_answers("flask-rawxml-silentpost"))
        out = self.inventory.check_replacement(
            files=json.dumps(
                [
                    {
                        "path": "routes.py",
                        "excerpt": (
                            "POST https://apitest.visaacceptance.com/uc/v1/sessions "
                            "allowedPaymentTypes PANENTRY targetOrigins https://shop.example.com "
                            "encryptedRequest encryptedResponse RSA-OAEP-256 "
                            "https://shop.example.com/thanks https://shop.example.com/cart "
                            "completeMandate AUTH /pts/v2/payments "
                            "x_SHA2_Hash silent-post"
                        ),
                    }
                ]
            ),
            answers=json.dumps(answers),
            source_files=corpus_files("flask-rawxml-silentpost"),
        )
        self.assertIn("Silent Post or Authorize.Net webhook handler is still in the replacement", out)
        self.assertIn("Detected workstream `arb_to_subscriptions` has no replacement", out)

    def test_answered_locale_and_payment_types_are_not_samples(self) -> None:
        out = self._check("dotnet-accepthosted-cim")
        self.assertIn("Pass: `yes`", out)
        self.assertNotIn("sample locale", out)
        self.assertNotIn("sample payment type", out)
        self.assertNotIn("Amount changed or dropped", out)

    def test_completed_replacement_fixtures_pass(self) -> None:
        for case in ("dotnet-accepthosted-cim", "flask-rawxml-silentpost", "node-express-aim-arb"):
            out = self._check(case)
            self.assertIn("Pass: `yes`", out, case)
            self.assertIn("No replacement flags", out, case)


class PlatformTests(StructuredTestCase):
    """H. Platform AND module for a plugin swap; disabled modules; underscore ids; connectors."""

    def test_disabled_module_is_not_a_plugin_swap(self) -> None:
        text = self.inventory.inventory_anet_integration(corpus_files("negative-disabled-magento"))
        fields = block(text, "inventory")
        self.assertEqual(fields["platforms"], ["adobe_commerce"])
        self.assertEqual(fields["platform_module_shown"], [])
        self.assertNotIn("plugin_swap", fields["workstreams"])
        self.assertIn("installed but disabled", text)
        self.assertEqual(fields["open_question_ids"], [])

    def test_underscore_ids_match_their_family(self) -> None:
        rows = detect_platforms("class X extends WC_Payment_Gateway {}\n$g[] = 'WC_Gateway_Authorize_Net_CIM_Credit_Card';")
        woo = [r for r in rows if r["id"] == "woocommerce"][0]
        self.assertTrue(woo["anet_module_shown"])

    def test_platform_alone_is_not_a_plugin_swap(self) -> None:
        rows = detect_platforms("class Shop extends WC_Payment_Gateway {}")
        self.assertFalse(rows[0]["anet_module_shown"])

    def test_custom_accounting_connector_is_code(self) -> None:
        text = self.inventory.inventory_anet_integration(corpus_files("isv-quickbooks-connector"))
        fields = block(text, "inventory")
        self.assertNotIn("plugin_swap", fields["workstreams"])
        self.assertIn("is code, not a plugin swap", text)

    def test_magento_module_names_accept_js_and_payer_auth(self) -> None:
        text = self.inventory.inventory_anet_integration(corpus_files("isv-magento-store"))
        fields = block(text, "inventory")
        self.assertEqual(fields["product"], "Accept.js")
        self.assertIn("payer_authentication", fields["companions"])
        self.assertIn("removed in Magento 2.4", text)


class WordingTests(unittest.TestCase):
    """Locked wording: existing CIM/ARB data needs the official PCI-compliant data transfer."""

    def test_no_manual_move_wording_left(self) -> None:
        src = ROOT / "src" / "anet_vas_smb_mcp"
        for path in list(src.rglob("*.py")) + list(src.rglob("*.json")):
            text = path.read_text(encoding="utf-8").lower()
            with self.subTest(path=path.name):
                self.assertNotIn("manual per-merchant move", text)
                self.assertNotIn("manual move", text)

    def test_map_concept_and_flows_use_data_transfer(self) -> None:
        from anet_vas_smb_mcp.tools.coverage_tools import CoverageToolHandler

        handler = MigrationToolHandler()
        self.assertIn("official PCI-compliant data transfer", handler.map_anet_concept("CIM"))
        self.assertIn("official PCI-compliant data transfer", handler.get_migration_checklist())
        coverage = CoverageToolHandler()
        self.assertIn("official PCI-compliant data transfer", coverage.get_integration_flow("cim_to_tms"))
        self.assertIn("official PCI-compliant data transfer", coverage.get_integration_flow("arb_to_rbs"))


class OpenQuestionsUnitTests(unittest.TestCase):
    def test_nothing_to_ask_without_anet_code(self) -> None:
        facts = facts_for(("app.py", "def hello():\n    return 'catalog only'"))
        self.assertEqual(_open_questions("unidentified", facts, {}), [])

    def test_every_question_has_a_stage(self) -> None:
        facts = _collect_facts(json.loads(corpus_files("sales-sim-shop")))
        product, _, _ = _detect_product(facts, "")
        questions = _open_questions(product, facts, {})
        self.assertTrue(questions)
        self.assertTrue(all(q["stage"] in {"start", "go_live"} for q in questions))


if __name__ == "__main__":
    unittest.main()
