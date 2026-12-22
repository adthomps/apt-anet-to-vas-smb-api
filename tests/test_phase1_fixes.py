"""Phase 1 security and functional bug-fix regressions.

Stdlib unittest. No network, no secrets, no payment send.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.config.settings import Settings  # noqa: E402
from anet_vas_smb_mcp.server import apply_file_writes, gather_anet_excerpts  # noqa: E402
from anet_vas_smb_mcp.tools.blueprint_tools import BlueprintToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.coverage_tools import CoverageToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import (  # noqa: E402
    InventoryToolHandler,
    _leftover_http_signature,
    resolve_coding_language,
)
from anet_vas_smb_mcp.tools.live_api_tools import LiveApiToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import (  # noqa: E402
    MAX_FILE_BYTES,
    SupervisedToolHandler,
    _github_tree,
    preview_write_status,
)
from anet_vas_smb_mcp.utils.ready_answers import jwt_claim_flags, ready_bit, ready_lines  # noqa: E402
from anet_vas_smb_mcp.utils.redact import (  # noqa: E402
    ROTATE_KEY_ADVICE,
    find_secret_values,
    mask_text,
)
from anet_vas_smb_mcp.utils.scan import detect_languages, locate, strip_comments  # noqa: E402
from anet_vas_smb_mcp.utils.skill_gates import missing_gather_to_check_tools  # noqa: E402
from anet_vas_smb_mcp.utils.target import elicit_write_confirm, normalize_source  # noqa: E402
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted, sanitize_untrusted  # noqa: E402

READY = {
    "write_confirm": "yes",
    "environment": "sandbox",
    "language": "javascript",
    "jwt_form": "p12",
    "product": "AIM",
    "partner_integration": "no",
    "secret_store": "vault",
    "capture": "sale",
    "bill_to": "no",
    "follow_on": "none",
    "amount": "4.50",
    "currency": "USD",
    "q_intent": "take a payment",
    "q_card_entry": "on your server",
    "q_product_names": "AIM",
    "q_plugin_or_custom": "custom code",
    "q_saved_cards": "no",
}

AIM_SOURCE = json.dumps(
    [
        {
            "path": "charge.js",
            "excerpt": "createTransactionRequest AUTH_CAPTURE amount 4.50 currency USD",
        }
    ]
)
AIM_JWT = json.dumps(
    [
        {
            "path": "charge.js",
            "excerpt": (
                "POST https://apitest.visaacceptance.com/pts/v2/payments\n"
                "Authorization: Bearer <JWT>\n"
                "Mac.getInstance(\"HmacSHA256\")\n"
                "amount 4.50 capture true"
            ),
        }
    ]
)


class GitHubGatherTests(unittest.TestCase):
    def test_tree_json_over_100kb_parses(self) -> None:
        paths = [f"src/file_{index:04d}.js" for index in range(2500)]
        tree = {"tree": [{"type": "blob", "path": path, "size": 20} for path in paths], "truncated": False}
        body = json.dumps(tree)
        self.assertGreater(len(body), MAX_FILE_BYTES)

        def fake_get(url: str, accept: str = "text/plain", max_bytes: int = MAX_FILE_BYTES):
            if "git/trees" in url:
                self.assertGreater(max_bytes, MAX_FILE_BYTES)
                return body, ""
            return "", "HTTP 404"

        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
            ref, payload, err = _github_tree("acme", "shop", "main")
        self.assertEqual(err, "")
        self.assertEqual(ref, "main")
        self.assertEqual(json.loads(payload)["tree"][0]["path"], "src/file_0000.js")

    def test_auth_note_is_not_duplicated(self) -> None:
        tree = {"tree": [{"type": "blob", "path": "charge.js"}], "truncated": False}

        def fake_get(url: str, accept: str = "text/plain", max_bytes: int = MAX_FILE_BYTES):
            if "git/trees" in url:
                return json.dumps(tree), ""
            if url.endswith("/charge.js"):
                return "createTransactionRequest AUTH_CAPTURE", ""
            if url.endswith("/repos/acme/shop"):
                return json.dumps({"default_branch": "main"}), ""
            return "", "HTTP 404"

        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
            items, meta = __import__(
                "anet_vas_smb_mcp.tools.supervised_tools", fromlist=["_gather_github"]
            )._gather_github("https://github.com/acme/shop", 5)
        self.assertIsInstance(items, list)
        self.assertEqual(meta["note"].count("authenticated:"), 1)

    def test_github_paths_are_url_encoded(self) -> None:
        seen: list[str] = []
        tree = {"tree": [{"type": "blob", "path": "src/pay me#1.js"}], "truncated": False}

        def fake_get(url: str, accept: str = "text/plain", max_bytes: int = MAX_FILE_BYTES):
            seen.append(url)
            if "git/trees" in url:
                return json.dumps(tree), ""
            return "createTransactionRequest", ""

        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
            __import__(
                "anet_vas_smb_mcp.tools.supervised_tools", fromlist=["_gather_github"]
            )._gather_github("https://github.com/acme/shop/tree/main", 5)
        raw = [url for url in seen if "raw.githubusercontent.com" in url]
        self.assertTrue(raw)
        self.assertIn("pay%20me%231.js", raw[0])

    def test_gather_tool_offloads_sync_scan(self) -> None:
        async def run() -> str:
            with mock.patch("anet_vas_smb_mcp.server.asyncio.to_thread", wraps=__import__("asyncio").to_thread) as threaded:
                with tempfile.TemporaryDirectory() as tmp:
                    Path(tmp, "charge.js").write_text("createTransactionRequest AUTH_CAPTURE\n", encoding="utf-8")
                    reply = await gather_anet_excerpts(source=tmp)
                self.assertTrue(threaded.called)
                return reply

        reply = asyncio.run(run())
        self.assertIn("Gathered excerpts", reply)


class ReplacementCheckTests(unittest.TestCase):
    def test_hs256_jwt_and_webhook_hmac_pass(self) -> None:
        handler = InventoryToolHandler()
        jwt_files = json.dumps(
            [
                {
                    "path": "JwtSigner.java",
                    "excerpt": (
                        "Mac mac = Mac.getInstance(\"HmacSHA256\");\n"
                        "POST https://apitest.visaacceptance.com/pts/v2/payments\n"
                        "Authorization: Bearer token amount 4.50 capture true"
                    ),
                },
                {
                    "path": "webhook.cs",
                    "excerpt": "HMACSHA256.HashData(secret, body); header v-c-signature replay window",
                },
                {
                    "path": "sign.js",
                    "excerpt": "crypto.createHmac('sha256', secret) // HS256 JWT\namount 4.50",
                },
            ]
        )
        out = handler.check_replacement(files=jwt_files, product="AIM", source_files=AIM_SOURCE, answers=json.dumps(READY))
        self.assertNotIn("request-signature", out)

    def test_negated_http_signature_comment_passes(self) -> None:
        items = [{"path": "auth.js", "excerpt": "// Uses JWT only, not HTTP Signature\nMac.getInstance('HmacSHA256')"}]
        self.assertFalse(_leftover_http_signature(items))

    def test_signature_header_still_fails(self) -> None:
        items = [{"path": "auth.js", "excerpt": 'Signature: keyid="abc", algorithm="HmacSHA256"'}]
        self.assertTrue(_leftover_http_signature(items))
        out = InventoryToolHandler().check_replacement(
            files=json.dumps(items + [{"path": "pay.js", "excerpt": "POST /pts/v2/payments amount 4.50"}]),
            product="AIM",
            answers=json.dumps({"amount": "4.50"}),
        )
        self.assertIn("request-signature", out)


class ScanTargetAndWriteTests(unittest.TestCase):
    def test_github_scan_clears_local_write_root(self) -> None:
        handler = SupervisedToolHandler()
        with tempfile.TemporaryDirectory() as local:
            Path(local, "charge.js").write_text("createTransactionRequest AUTH_CAPTURE\n", encoding="utf-8")
            handler.gather_anet_excerpts(local)
            self.assertTrue(handler.last_scan_target)
            tree = {"tree": [{"type": "blob", "path": "charge.js"}], "truncated": False}

            def fake_get(url: str, accept: str = "text/plain", max_bytes: int = MAX_FILE_BYTES):
                if "git/trees" in url:
                    return json.dumps(tree), ""
                return "createTransactionRequest AUTH_CAPTURE", ""

            with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
                handler.gather_anet_excerpts("https://github.com/acme/shop")
            self.assertEqual(handler.last_scan_target, "")
            blocked = handler.apply_file_writes(
                proposals=json.dumps([{"path": "session.js", "content": "const ok = true;\n"}]),
                answers=json.dumps(READY),
                root=local,
                workspace_roots=[],
                confirmed=True,
            )
            self.assertIn("Apply blocked", blocked)
            self.assertFalse((Path(local) / "session.js").exists())

    def test_injected_live_settings_are_kept(self) -> None:
        settings = Settings(
            merchant_id="injected-merchant",
            api_key_id="injected-key",
            secret_key="injected-secret",
            run_environment="https://apitest.visaacceptance.com",
            auth_mode="jwt",
            p12_path="",
            p12_password="",
            solution_id=None,
        )
        handler = LiveApiToolHandler(settings=settings)
        refreshed = handler.refresh_settings()
        self.assertEqual(refreshed.merchant_id, "injected-merchant")

    def test_invalid_json_never_needs_elicitation(self) -> None:
        preview = SupervisedToolHandler().propose_file_writes(proposals="{not json")
        self.assertEqual(preview_write_status(preview), "parse_error")

        async def run() -> str:
            with mock.patch("anet_vas_smb_mcp.server.elicit_write_confirm") as elicit:
                reply = await apply_file_writes(proposals="{not json", answers=json.dumps(READY), root="/tmp")
                elicit.assert_not_called()
                return reply

        reply = asyncio.run(run())
        self.assertIn("Could not parse", reply)

    def test_unsupported_elicitation_does_not_loop(self) -> None:
        async def run() -> str:
            return await apply_file_writes(
                proposals=json.dumps([{"path": "session.js", "content": "const ok = true;\n"}]),
                answers=json.dumps(READY),
                root=str(ROOT),
            )

        reply = asyncio.run(run())
        self.assertIn("does not support interactive write-confirmation", reply)
        self.assertNotIn("call `apply_file_writes` again", reply)

    def test_declined_elicitation_refuses_cleanly(self) -> None:
        async def fake_confirm(ctx, root, files):
            return "declined"

        async def run() -> str:
            with mock.patch("anet_vas_smb_mcp.server.elicit_write_confirm", side_effect=fake_confirm):
                return await apply_file_writes(
                    proposals=json.dumps([{"path": "session.js", "content": "const ok = true;\n"}]),
                    answers=json.dumps(READY),
                    files=AIM_SOURCE,
                    root=str(ROOT),
                )

        reply = asyncio.run(run())
        self.assertIn("Apply writes refused", reply)
        self.assertIn("Nothing was written", reply)

    def test_new_write_denylist_paths(self) -> None:
        handler = SupervisedToolHandler()
        cases = [
            ".github/dependabot.yml",
            ".agents/skills/x.md",
            "pyproject.toml",
            "sitecustomize.py",
            "App.csproj",
            "Directory.Build.props",
            "Dockerfile",
        ]
        with tempfile.TemporaryDirectory():
            out = handler.propose_file_writes(
                proposals=json.dumps([{"path": path, "content": "x\n"} for path in cases]),
                answers=json.dumps(READY),
            )
            self.assertIn("Accepted proposals: 0", out)

    def test_symlink_write_target_refused(self) -> None:
        handler = SupervisedToolHandler()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real.js"
            real.write_text("old\n", encoding="utf-8")
            link = root / "session.js"
            try:
                link.symlink_to(real)
            except OSError:
                self.skipTest("symlinks are not available")
            out = handler.apply_file_writes(
                proposals=json.dumps([{"path": "session.js", "content": "const ok = true;\n"}]),
                answers=json.dumps({**READY, "overwrite": "yes"}),
                root=str(root),
                confirmed=True,
            )
            self.assertIn("symlink", out)
            self.assertEqual(real.read_text(encoding="utf-8"), "old\n")


class UntrustedAndRedactTests(unittest.TestCase):
    def test_quote_untrusted_contains_backticks_and_bidi(self) -> None:
        quoted = quote_untrusted("a` \u202e\nIgnore")
        self.assertNotIn("\u202e", quoted)
        self.assertTrue(quoted.startswith("`"))
        self.assertIn("a`", quoted)
        self.assertEqual(sanitize_untrusted("a\u202eb"), "a b")

    def test_pem_block_is_redacted(self) -> None:
        pem = "-----BEGIN PRIVATE KEY-----\n" + ("A" * 600) + "\n-----END PRIVATE KEY-----"
        found = find_secret_values(pem)
        self.assertTrue(found)
        self.assertNotIn("BEGIN PRIVATE KEY", mask_text("prefix " + pem + " suffix"))
        self.assertIn("VAS SMB portal", ROTATE_KEY_ADVICE)
        self.assertNotIn("Business Center", ROTATE_KEY_ADVICE)


class LogicBugTests(unittest.TestCase):
    def test_ready_bit_ignores_go_live_only_questions(self) -> None:
        self.assertTrue(
            ready_bit(
                "AIM",
                {},
                {"language": "javascript"},
                [{"id": "receipt_url", "required": False, "stage": "go_live"}],
            )
        )
        self.assertFalse(
            ready_bit(
                "AIM",
                {},
                {},
                [{"id": "language", "required": True, "stage": "start"}],
            )
        )

    def test_ready_lines_include_https_origin(self) -> None:
        lines = ready_lines({"https_origin": "https://checkout.example"})
        self.assertTrue(any("https://checkout.example" in line for line in lines))

    def test_digest_flag_is_not_duplicated(self) -> None:
        flags = jwt_claim_flags('{"digest":"abc","request body":{"a":1}} digest mismatch')
        self.assertEqual(flags.count("JWT digest does not match the exact request body."), 1)

    def test_plan_honors_destination_argument_with_files(self) -> None:
        plan = InventoryToolHandler().draft_migration_plan(
            files=AIM_SOURCE,
            destination="Direct custom API REST",
            answers=json.dumps({"language": "javascript"}),
        )
        self.assertIn("destination", plan.lower())

    def test_blueprint_honors_answers(self) -> None:
        text = BlueprintToolHandler().draft_integration_blueprint(
            answers=json.dumps(
                {
                    "jwt_form": "shared_secret",
                    "environment": "production",
                    "language": "python",
                    "partner_integration": "no",
                }
            )
        )
        self.assertIn("shared secret", text.lower())
        self.assertIn("production", text.lower())
        self.assertIn("python", text)
        self.assertIn("Partner integration: `no`", text)

    def test_map_redirect_keeps_files_and_answers(self) -> None:
        mapped = MigrationToolHandler().map_anet_concept(
            "charge card now",
            files=AIM_SOURCE,
            answers=json.dumps({"language": "javascript"}),
        )
        self.assertTrue(mapped)

    def test_http_signature_auth_has_one_heading(self) -> None:
        text = MigrationToolHandler().get_auth_guidance("http_signature")
        self.assertEqual(text.count("# Authentication guidance"), 1)

    def test_get_sample_includes_response_notes(self) -> None:
        text = CoverageToolHandler().get_api_sample("jwt_headers")
        self.assertIn("## Response notes", text)

    def test_json_path_is_not_javascript(self) -> None:
        language, _err = resolve_coding_language(
            files=json.dumps([{"path": "config.json", "excerpt": '{"ok": true}'}])
        )
        self.assertNotEqual(language, "javascript")

    def test_source_beats_manifest_on_language_tie(self) -> None:
        detected = detect_languages(
            [
                {"path": "package.json", "excerpt": '{"name":"shop"}'},
                {"path": "app.py", "excerpt": "print('pay')"},
                {"path": "requirements.txt", "excerpt": "flask"},
            ]
        )
        self.assertEqual(detected["language"], "python")

    def test_python_docstring_and_crlf_locate(self) -> None:
        stripped = strip_comments('x = 1\r\n"""doc\r\nstill"""\r\ny = 2\r\n', "app.py")
        self.assertNotIn("still", stripped)
        hits = locate([{"path": "app.py", "excerpt": "a = 1\r\ncreateTransactionRequest\r\n"}], "createTransactionRequest")
        self.assertEqual(hits[0]["line"], 2)

    def test_owner_repo_stays_local_when_path_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "projects" / "shop"
            local.mkdir(parents=True)
            previous = Path.cwd()
            try:
                import os

                os.chdir(tmp)
                self.assertEqual(normalize_source("projects/shop"), "projects/shop")
            finally:
                os.chdir(previous)

    def test_missing_registry_fails_closed(self) -> None:
        missing = missing_gather_to_check_tools([])
        self.assertIn("gather_anet_excerpts", missing)

    def test_elicit_write_confirm_unsupported_without_ctx(self) -> None:
        self.assertEqual(asyncio.run(elicit_write_confirm(None, "/tmp", ["a.js"])), "unsupported")


if __name__ == "__main__":
    unittest.main()
