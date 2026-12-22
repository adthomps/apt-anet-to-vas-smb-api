"""PR 6: multi-tenant guidance, GitHub default branch, optional token, private-repo and rate-limit messages.

No network: every GitHub call goes through a fake opener.
"""

from __future__ import annotations

import io
import json
import os
import unittest
from email.message import Message
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.error import HTTPError

from anet_vas_smb_mcp.tools import supervised_tools as st
from anet_vas_smb_mcp.tools.inventory_tools import (
    InventoryToolHandler,
    _collect_facts,
    _open_questions,
)
from anet_vas_smb_mcp.tools.move_tools import MoveToolHandler
from anet_vas_smb_mcp.utils.multitenant import detect_multi_tenant
from anet_vas_smb_mcp.utils.workstreams import workstream_ids

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "eval" / "corpus"
TOKEN = "ghp_TESTTOKEN0123456789abcdefSECRET"


def _corpus_files(case: str) -> str:
    src = CORPUS / case / "src"
    rows = []
    for path in sorted(src.rglob("*")):
        if path.is_file():
            rows.append({"path": path.relative_to(src).as_posix(), "excerpt": path.read_text(encoding="utf-8")})
    return json.dumps(rows)


class _Response(io.BytesIO):
    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def _http_error(url: str, code: int, headers: dict[str, str] | None = None) -> HTTPError:
    msg = Message()
    for key, value in (headers or {}).items():
        msg[key] = value
    return HTTPError(url, code, "error", msg, io.BytesIO(b""))


class FakeGitHub:
    """Routes requests by URL; records each request's URL and headers."""

    def __init__(self, routes: dict[str, Any]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, request: Any, timeout: float = 0) -> _Response:
        url = request.full_url
        self.calls.append((url, {k.lower(): v for k, v in request.header_items()}))
        for prefix, result in self.routes.items():
            if url.startswith(prefix):
                if isinstance(result, HTTPError):
                    raise result
                body = result if isinstance(result, (bytes, str)) else json.dumps(result)
                return _Response(body.encode() if isinstance(body, str) else body)
        raise _http_error(url, 404)


def _patch_open(fake: FakeGitHub):
    """Patch whichever opener the module uses (``urlopen`` here; ``_OPENER.open`` after hardening)."""
    if hasattr(st, "_OPENER"):
        return mock.patch.object(st._OPENER, "open", side_effect=fake)
    return mock.patch.object(st, "urlopen", side_effect=fake)


API = "https://api.github.com/repos/acme/shop"
RAW = "https://raw.githubusercontent.com/acme/shop"
CHARGE = "from authorizenet import apicontractsv1\nreq = apicontractsv1.createTransactionRequest()\n"


def _tree(paths: list[str]) -> dict[str, Any]:
    return {"tree": [{"type": "blob", "path": p} for p in paths], "truncated": False}


class GitHubDefaultBranchTests(unittest.TestCase):
    def setUp(self) -> None:
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in {"GITHUB_TOKEN", "GH_TOKEN", "ANET_VAS_SMB_GITHUB_TOKEN"}
        }
        self._env = mock.patch.dict(os.environ, env, clear=True)
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()

    def test_default_branch_from_repo_api(self) -> None:
        fake = FakeGitHub(
            {
                f"{API}/git/trees/develop": _tree(["app/charge.py"]),
                f"{RAW}/develop/app/charge.py": CHARGE,
                API: {"default_branch": "develop"},
            }
        )
        with _patch_open(fake):
            items, meta = st._gather_github("https://github.com/acme/shop", 10)
        self.assertIsInstance(items, list)
        self.assertEqual(meta.get("ref"), "develop")
        urls = [url for url, _ in fake.calls]
        self.assertEqual(urls[0], API)
        self.assertIn(f"{API}/git/trees/develop?recursive=1", urls)
        self.assertNotIn(f"{API}/git/trees/main?recursive=1", urls)
        self.assertEqual(meta.get("authenticated"), "no")

    def test_falls_back_to_main_then_master(self) -> None:
        fake = FakeGitHub(
            {
                f"{API}/git/trees/master": _tree(["app/charge.py"]),
                f"{RAW}/master/app/charge.py": CHARGE,
                # Repo API and trees/main 404 (default route).
            }
        )
        with _patch_open(fake):
            items, meta = st._gather_github("https://github.com/acme/shop", 10)
        self.assertIsInstance(items, list)
        self.assertEqual(meta.get("ref"), "master")
        urls = [url for url, _ in fake.calls]
        self.assertLess(urls.index(f"{API}/git/trees/main?recursive=1"), urls.index(f"{API}/git/trees/master?recursive=1"))

    def test_branch_in_url_skips_repo_lookup(self) -> None:
        fake = FakeGitHub({f"{API}/git/trees/v2": _tree(["a.py"]), f"{RAW}/v2/a.py": CHARGE})
        with _patch_open(fake):
            items, meta = st._gather_github("https://github.com/acme/shop/tree/v2", 10)
        self.assertEqual(meta.get("ref"), "v2")
        self.assertNotIn(API, [url for url, _ in fake.calls])

    def test_token_sent_only_to_github_hosts_and_never_printed(self) -> None:
        fake = FakeGitHub(
            {
                f"{API}/git/trees/main": _tree(["app/charge.py"]),
                f"{RAW}/main/app/charge.py": CHARGE,
                API: {"default_branch": "main"},
            }
        )
        with mock.patch.dict(os.environ, {"ANET_VAS_SMB_GITHUB_TOKEN": TOKEN}), _patch_open(fake):
            reply = st.SupervisedToolHandler().gather_anet_excerpts("https://github.com/acme/shop")
            self.assertEqual(st._github_auth_header("https://example.com/x"), {})
            self.assertEqual(st._github_auth_header("http://api.github.com/x"), {})
            self.assertEqual(st._github_auth_header("https://github.com/acme/shop"), {})
        self.assertTrue(fake.calls)
        for url, headers in fake.calls:
            self.assertTrue(url.startswith(("https://api.github.com/", "https://raw.githubusercontent.com/")), url)
            self.assertEqual(headers.get("authorization"), f"Bearer {TOKEN}")
        self.assertNotIn(TOKEN, reply)
        self.assertIn("authenticated: yes", reply)

    def test_ambient_github_tokens_are_ignored(self) -> None:
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": TOKEN, "GH_TOKEN": TOKEN}):
            self.assertEqual(st._github_auth_header(f"{API}"), {})
        with mock.patch.dict(os.environ, {"ANET_VAS_SMB_GITHUB_TOKEN": TOKEN}):
            self.assertEqual(st._github_auth_header(f"{API}"), {"Authorization": f"Bearer {TOKEN}"})
        self.assertEqual(st._github_auth_header(f"{API}"), {})
        fake = FakeGitHub({f"{API}/git/trees/main": _tree(["a.py"]), f"{RAW}/main/a.py": CHARGE, API: {"default_branch": "main"}})
        with _patch_open(fake):
            reply = st.SupervisedToolHandler().gather_anet_excerpts("https://github.com/acme/shop")
        self.assertTrue(all("authorization" not in headers for _, headers in fake.calls))
        self.assertIn("authenticated: no", reply)

    def test_private_repo_message(self) -> None:
        fake = FakeGitHub({})  # everything 404s
        with _patch_open(fake):
            reply = st.SupervisedToolHandler().gather_anet_excerpts("https://github.com/acme/shop")
        self.assertIn("# Gather refused", reply)
        self.assertIn("private", reply)
        self.assertIn("ANET_VAS_SMB_GITHUB_TOKEN", reply)
        self.assertIn("clone the repository locally", reply)
        self.assertIn("authenticated: no", reply)

    def test_private_repo_message_with_token_never_prints_it(self) -> None:
        fake = FakeGitHub({API: _http_error(API, 403)})
        with mock.patch.dict(os.environ, {"ANET_VAS_SMB_GITHUB_TOKEN": TOKEN}), _patch_open(fake):
            reply = st.SupervisedToolHandler().gather_anet_excerpts("https://github.com/acme/shop")
        self.assertNotIn(TOKEN, reply)
        self.assertIn("authenticated: yes", reply)
        self.assertIn("scopes", reply)

    def test_rate_limit_message_with_reset_time(self) -> None:
        limited = _http_error(API, 403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1893456000"})
        fake = FakeGitHub({API: limited})
        with _patch_open(fake):
            reply = st.SupervisedToolHandler().gather_anet_excerpts("https://github.com/acme/shop")
        self.assertIn("rate limit", reply)
        self.assertIn("2030-01-01 00:00 UTC", reply)
        self.assertIn("ANET_VAS_SMB_GITHUB_TOKEN", reply)
        # Rate limited: no fallback probing of main/master.
        self.assertEqual([url for url, _ in fake.calls], [API])


SYNTHETIC = [
    {
        "path": "models.py",
        "excerpt": "class Merchant(Base):\n    id = Column(Integer)\n    api_login_id = Column(String)\n    transaction_key = Column(String)\n",
    },
    {
        "path": "pay.py",
        "excerpt": (
            "from authorizenet import apicontractsv1\n"
            "def charge(m):\n"
            "    auth = apicontractsv1.merchantAuthenticationType()\n"
            "    auth.name = m.api_login_id\n"
            "    req = apicontractsv1.createTransactionRequest()\n"
        ),
    },
]
SINGLE = [
    {
        "path": "pay.py",
        "excerpt": (
            "import os\nfrom authorizenet import apicontractsv1\n"
            "auth = apicontractsv1.merchantAuthenticationType()\n"
            "auth.name = os.environ['ANET_API_LOGIN_ID']\n"
            "auth.transactionKey = os.environ['ANET_TRANSACTION_KEY']\n"
            "req = apicontractsv1.createTransactionRequest()\n"
        ),
    }
]


class MultiTenantDetectionTests(unittest.TestCase):
    def test_corpus_case_is_multi_tenant(self) -> None:
        facts = _collect_facts(json.loads(_corpus_files("isv-multitenant-saas")))
        self.assertTrue(facts["multi_tenant"])
        paths = {loc["path"] for loc in facts["multi_tenant_locations"]}
        self.assertIn("db/migrations/0003_tenant_gateways.sql", paths)
        self.assertIn("app/models/tenant_gateway.py", paths)
        self.assertTrue(facts["anet_solution_id_locations"])

    def test_minimal_synthetic(self) -> None:
        self.assertTrue(detect_multi_tenant(SYNTHETIC)["multi_tenant"])
        facts = _collect_facts(SYNTHETIC)
        self.assertTrue(facts["multi_tenant"])
        self.assertIn("partner_onboarding", workstream_ids("AIM", facts))

    def test_single_merchant_is_not_multi_tenant(self) -> None:
        self.assertFalse(_collect_facts(SINGLE)["multi_tenant"])

    def test_sql_schema_and_loop_signals(self) -> None:
        sql = [{"path": "schema.sql", "excerpt": "CREATE TABLE gw (\n  x_login_id VARCHAR(40),\n  trans_key TEXT\n);\n"}]
        self.assertTrue(detect_multi_tenant(sql)["multi_tenant"])
        loop = [
            {
                "path": "batch.py",
                "excerpt": "for m in active_merchants:\n    auth.name = m.creds\n    auth.transactionKey = m.transaction_secret\n",
            }
        ]
        self.assertTrue(detect_multi_tenant(loop)["multi_tenant"])

    def test_anet_solution_id_forms(self) -> None:
        for text in ("tx.solution.id = SID", "$tx->setSolution($s);", "<solution><id>AAA</id></solution>"):
            found = detect_multi_tenant([{"path": "x.php", "excerpt": text}])["solution_id"]
            self.assertTrue(found, text)

    def test_per_transaction_questions_not_asked(self) -> None:
        facts = _collect_facts(json.loads(_corpus_files("isv-multitenant-saas")))
        ids = {q["id"] for q in _open_questions("Accept.js", facts, {})}
        self.assertFalse(ids & {"amount", "currency", "country"})
        self.assertIn("vas_boarding_scope", ids)


class MultiTenantPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.files = _corpus_files("isv-multitenant-saas")

    def _assert_section(self, text: str) -> None:
        self.assertIn("Multi-tenant move (per tenant)", text)
        self.assertIn("| Tenant | Organization ID | Key ID |", text)
        self.assertIn("existing secret store", text)
        self.assertIn("never a new secret-file layout", text)
        self.assertIn("onboarding or settings screen", text)
        self.assertIn("boarding or partner onboarding", text)
        self.assertIn("does not invent", text)
        self.assertIn("pilot tenant first", text)
        self.assertIn("refund-only use until that tenant's last refund window closes", text)
        self.assertIn("official PCI-compliant data transfer, per tenant", text)
        self.assertIn("An Authorize.Net solution ID is not a VAS SMB `clientReferenceInformation.partner.solutionId`", text)
        self.assertIn("Ask the partner team for the VAS one", text)
        self.assertIn("per transaction", text)
        self.assertNotIn("AAA100302", text.split("Multi-tenant move")[1].split("## Files")[0])

    def test_plan_section(self) -> None:
        plan = InventoryToolHandler().draft_migration_plan(files=self.files)
        self._assert_section(plan)
        self.assertNotIn("`currency` (required)", plan)
        self.assertNotIn("`country` (required)", plan)
        self.assertIn("There is no dual run.", plan)

    def test_isv_report_section(self) -> None:
        report = MoveToolHandler().write_discovery_report(files=self.files, audience="isv_developer")
        self.assertIn("Multi-tenant move (per tenant)", report)
        self.assertIn("An Authorize.Net solution ID is not a VAS SMB", report)

    def test_inventory_flag(self) -> None:
        from anet_vas_smb_mcp.utils.structured import STRUCTURED_ENV, extract_blocks

        with mock.patch.dict(os.environ, {STRUCTURED_ENV: "1"}):
            inv = InventoryToolHandler().inventory_anet_integration(files=self.files)
        self.assertIn("multi_tenant: yes", inv)
        self.assertTrue(extract_blocks(inv)[-1]["multi_tenant"])

    def test_merchant_owner_wording(self) -> None:
        report = MoveToolHandler().write_discovery_report(files=self.files, audience="merchant_owner")
        self.assertIn("your platform's merchants", report)
        self.assertNotIn("the business takes payments", report)

    def test_single_merchant_has_no_section(self) -> None:
        plan = InventoryToolHandler().draft_migration_plan(files=json.dumps(SINGLE))
        self.assertNotIn("Multi-tenant move", plan)
        owner = MoveToolHandler().write_discovery_report(files=json.dumps(SINGLE), audience="merchant_owner")
        # The plain-language owner report (PR 38) has no "the business takes payments" line any more;
        # a single merchant simply gets no multi-tenant wording.
        self.assertNotIn("your platform's merchants", owner)


class ShopifyGatewayNameTests(unittest.TestCase):
    def test_gateway_name_is_code_plus_admin_switch(self) -> None:
        plan = InventoryToolHandler().draft_migration_plan(files=_corpus_files("isv-shopify-app"))
        self.assertNotIn("plugin_swap", plan)
        self.assertIn("app/routes/webhooks.orders.paid.jsx", plan)
        self.assertNotIn("Plugin swap: no code files change.", plan)
        self.assertIn("`q_intent`", plan)
        self.assertNotIn("No excerpts were passed", plan)


if __name__ == "__main__":
    unittest.main()
