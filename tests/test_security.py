"""Security regression tests: secret masking, secret-file denylist, write gates,
proposal content checks, symlinks, huge/binary files, GitHub URL handling, dead code,
and tool annotations.

Stdlib unittest. No network, no secrets (all key-like values below are made up).
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.prompts import errors  # noqa: E402
from anet_vas_smb_mcp.server import mcp  # noqa: E402
from anet_vas_smb_mcp.services import local_scanner  # noqa: E402
from anet_vas_smb_mcp.tools import supervised_tools  # noqa: E402
from anet_vas_smb_mcp.tools.inventory_tools import is_secret_path_name  # noqa: E402
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler  # noqa: E402
from anet_vas_smb_mcp.utils.redact import (  # noqa: E402
    REDACTED,
    ROTATE_KEY_ADVICE,
    find_pans,
    mask_named_values,
    mask_secrets,
    redact_echo,
)

FAKE_B64 = "Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MA=="
FAKE_TK = "5Ab12cD34eF56gH7"
READY_ANSWERS = {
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


def tool_text(result) -> str:
    if hasattr(result, "content"):
        return "\n".join(getattr(item, "text", "") for item in (result.content or []))
    content = result[0] if isinstance(result, tuple) else result
    return "\n".join(getattr(item, "text", "") for item in content)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def try_symlink(src: Path, dst: Path, is_dir: bool = False) -> bool:
    try:
        os.symlink(src, dst, target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        return False
    return True


def propose(proposals, answers=None, mode="dry_run", root="") -> str:
    handler = SupervisedToolHandler()
    payload = json.dumps(proposals)
    answer_json = json.dumps(answers if answers is not None else READY_ANSWERS)
    if mode == "apply":
        return handler.apply_file_writes(
            proposals=payload,
            answers=answer_json,
            root=root,
        )
    return handler.propose_file_writes(
        proposals=payload,
        answers=answer_json,
        mode=mode,
        root=root,
    )


class MaskingHelperTests(unittest.TestCase):
    """Finding 1: one shared masking helper."""

    def test_masks_named_forms(self):
        cases = [
            f"webhook sharedSecret={FAKE_B64} failing",
            f"transactionKey: {FAKE_TK}",
            f'{{"transactionKey":"{FAKE_TK}"}}',
            f"<transactionKey>{FAKE_TK}</transactionKey>",
            f'merchantAuthentication.setTransactionKey("{FAKE_TK}")',
            f"ANET_TRANSACTION_KEY='{FAKE_TK}'",
            f"api_key = {FAKE_TK}",
            "password: hunter2222",
        ]
        for text in cases:
            masked, kinds = mask_secrets(text)
            self.assertIn(REDACTED, masked, text)
            self.assertNotIn(FAKE_TK, masked)
            self.assertNotIn(FAKE_B64, masked)
            self.assertNotIn("hunter2222", masked)
            self.assertIn("key", kinds)

    def test_env_lookups_and_placeholders_are_not_masked(self):
        for text in (
            "transactionKey = process.env.ANET_TRANSACTION_KEY",
            "secret_key: VAS_SMB_SECRET_KEY",
            'api_key = os.getenv("VAS_SMB_KEY_ID")',
            "password=<your-password>",
            "token = response.token",
        ):
            masked, kinds = mask_secrets(text)
            self.assertEqual(masked, text)
            self.assertEqual(kinds, set())

    def test_blobs_and_card_numbers(self):
        masked, kinds = mask_secrets(f"blob {FAKE_B64} and hex 0123456789abcdef0123456789abcdef")
        self.assertNotIn(FAKE_B64, masked)
        self.assertNotIn("0123456789abcdef0123456789abcdef", masked)
        self.assertIn("blob", kinds)
        masked, kinds = mask_secrets("card 4242 4242 4242 4242 and 5555555555554444")
        self.assertNotIn("4242 4242 4242 4242", masked)
        self.assertNotIn("5555555555554444", masked)
        self.assertIn("ending 4444", masked)
        self.assertIn("pan", kinds)
        self.assertEqual(find_pans("order 1234567890123 ref"), [])  # not Luhn-valid

    def test_urls_and_paths_are_not_blobs(self):
        text = "https://github.com/acme/app/tree/0123456789abcdef0123456789abcdef01234567 /Users/Jo/Projects/App2Thing/abc"
        self.assertEqual(mask_secrets(text)[0], text)

    def test_redact_echo_adds_rotation_advice_once(self):
        out = redact_echo(f"Unknown `{FAKE_TK}`", [f"transactionKey={FAKE_TK}"])
        self.assertNotIn(FAKE_TK, out)
        self.assertEqual(out.count(ROTATE_KEY_ADVICE), 1)
        self.assertIn("https://cte.acceptance.visa.com/", out)
        self.assertIn("Authorize.Net Merchant Interface", out)
        self.assertEqual(redact_echo("plain", ["overview"]), "plain")

    def test_unknown_topic_masks(self):
        out = errors.unknown_topic(f"webhook sharedSecret={FAKE_B64} failing", ["overview"])
        self.assertNotIn(FAKE_B64, out)
        self.assertIn(ROTATE_KEY_ADVICE, out)


class MaskingThroughToolsTests(unittest.TestCase):
    """Finding 1 through the MCP surface."""

    def test_troubleshoot_integration_does_not_echo_secret(self):
        result = asyncio.run(
            mcp.call_tool("troubleshoot_integration", {"symptom": f"webhook sharedSecret={FAKE_B64} failing"})
        )
        text = tool_text(result)
        # Free-text triage routes this to the webhook topic; the secret is still never echoed.
        self.assertIn("webhook_signature", text)
        self.assertNotIn(FAKE_B64, text)
        self.assertEqual(text.count(ROTATE_KEY_ADVICE), 1)

    def test_write_discovery_report_does_not_echo_source(self):
        source = f"merchant pasted: transactionKey={FAKE_TK} sharedSecret={FAKE_B64}"
        text = tool_text(asyncio.run(mcp.call_tool("write_discovery_report", {"source": source})))
        self.assertNotIn(FAKE_TK, text)
        self.assertNotIn(FAKE_B64, text)
        self.assertIn(ROTATE_KEY_ADVICE, text)

    def test_gather_handler_does_not_echo_source(self):
        text = SupervisedToolHandler().gather_anet_excerpts(f"transactionKey={FAKE_TK}")
        self.assertNotIn(FAKE_TK, text)

    def test_prompt_does_not_echo_symptom(self):
        result = asyncio.run(mcp.get_prompt("troubleshoot_vas_smb", {"symptom": f"401 apiKey={FAKE_B64}"}))
        text = "\n".join(message.content.text for message in result.messages)
        self.assertNotIn(FAKE_B64, text)
        self.assertIn(ROTATE_KEY_ADVICE, text)

    def test_map_concept_does_not_echo_secret(self):
        text = tool_text(asyncio.run(mcp.call_tool("map_anet_concept", {"anet_concept": f"transKey={FAKE_TK}"})))
        self.assertNotIn(FAKE_TK, text)


class SecretDenylistTests(unittest.TestCase):
    """Finding 2: wider secret-file denylist in gather and apply."""

    SECRET_NAMES = [
        ".env",
        ".env.local",
        ".env.local.json",
        "config/.env.production",
        "secrets.yml",
        "config/secrets.json",
        "app.secret.yaml",
        "server.pem",
        "server.key",
        "cert.p12",
        "cert.pfx",
        "certs/server.crt",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa.pub",
        ".npmrc",
        ".pypirc",
        ".netrc",
        ".git-credentials",
        "credentials",
        "credentials.json",
        "release.keystore",
        "store.jks",
        "env.production.txt",
        ".dev.vars",
    ]

    def test_secret_names_refused(self):
        for name in self.SECRET_NAMES:
            self.assertTrue(is_secret_path_name(name), name)
            self.assertTrue(is_secret_path_name(name.replace("/", "\\")), name)
        for name in ("charge.py", "appsettings.json", "secret_manager.py", "env.js", "README.md"):
            self.assertFalse(is_secret_path_name(name), name)

    def test_gather_refuses_secret_files_and_redacts_appsettings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in self.SECRET_NAMES:
                write(root / name, f"transactionKey={FAKE_TK}\n")
            write(root / "charge.py", "from authorizenet import apicontractsv1\n")
            write(
                root / "appsettings.json",
                json.dumps({"AuthorizeNet": {"ApiLoginId": "login123", "TransactionKey": FAKE_TK}}),
            )
            files, meta = SupervisedToolHandler().collect_excerpts(str(root))
            self.assertFalse(meta.get("error"), files)
            self.assertNotIn(FAKE_TK, files)
            paths = {item["path"] for item in json.loads(files)}
            self.assertEqual(paths, {"charge.py", "appsettings.json"})
            appsettings = next(item for item in json.loads(files) if item["path"] == "appsettings.json")
            self.assertIn("login123", appsettings["excerpt"])  # non-secret config kept
            self.assertIn(REDACTED, appsettings["excerpt"])
            self.assertIn(".env.local.json", meta["refused"])

    def test_apply_refuses_secret_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            proposals = [{"path": name, "content": "x = 1\n"} for name in (".env.local.json", "secrets.yml", ".npmrc")]
            out = propose(proposals, mode="apply", root=tmp)
            self.assertIn("Accepted proposals: 0", out)
            self.assertEqual(list(Path(tmp).iterdir()), [])


class WriteGateTests(unittest.TestCase):
    """Finding 3: no writes into code-execution paths; no silent overwrite."""

    def test_code_execution_paths_refused(self):
        paths = [
            ".git/hooks/pre-commit",
            ".git/config",
            ".github/workflows/x.yml",
            ".gitlab-ci.yml",
            ".circleci/config.yml",
            ".husky/pre-commit",
            "Jenkinsfile",
            "sub/.git/hooks/post-checkout",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = propose([{"path": p, "content": "echo hi\n"} for p in paths], mode="apply", root=tmp)
            for path in paths:
                self.assertIn("Accepted proposals: 0", out)
            self.assertTrue(
                "writes to editor, agent, git, hook, and CI paths are refused" in out
                or "git internals, hooks, and CI paths run code" in out
                or "writes to editor, agent, package, and CI files are refused" in out
            )
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_relative_escape_refused(self):
        out = propose([{"path": "../escape.js", "content": "x\n"}, {"path": "..\\win.js", "content": "x\n"}])
        self.assertIn("Accepted proposals: 0", out)
        self.assertIn("path must be relative to root", out)

    def test_existing_file_needs_overwrite_and_dry_run_shows_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            existing = write(Path(tmp) / "existing.js", "const a = 1;\nconst b = 2;\n")
            proposal = [{"path": "existing.js", "content": "const a = 1;\nconst b = 3;\n"}]
            dry = propose(proposal, root=tmp)
            self.assertIn("```diff", dry)
            self.assertIn("--- a/existing.js", dry)
            self.assertIn("-const b = 2;", dry)
            self.assertIn("+const b = 3;", dry)
            self.assertIn("Nothing was written", dry)

            blocked = propose(proposal, mode="apply", root=tmp)
            self.assertIn("file exists; set `answers.overwrite=yes`", blocked)
            self.assertEqual(existing.read_text(encoding="utf-8"), "const a = 1;\nconst b = 2;\n")

            allowed = propose(proposal, answers={**READY_ANSWERS, "overwrite": "yes"}, mode="apply", root=tmp)
            self.assertIn("- Wrote:", allowed)
            self.assertEqual(existing.read_text(encoding="utf-8"), "const a = 1;\nconst b = 3;\n")

    def test_new_file_still_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = propose([{"path": "src/session.js", "content": "const k = process.env.VAS_SMB_KEY_ID;\n"}], mode="apply", root=tmp)
            self.assertIn("- Wrote:", out)
            self.assertTrue((Path(tmp) / "src" / "session.js").is_file())


class ProposalContentTests(unittest.TestCase):
    """Finding 4: PANs, secret literals, and HTTP Signature in proposals are refused."""

    def test_card_numbers_refused(self):
        for card in ("4242424242424242", "5555 5555 5555 4444", "378282246310005"):
            out = propose([{"path": "cfg.js", "content": f"const card = '{card}';\n"}])
            self.assertIn("content holds a card number", out, card)

    def test_secret_literals_refused(self):
        for content in (
            f'{{"transactionKey":"{FAKE_TK}"}}',
            f"merchantAuth.setTransactionKey(\"{FAKE_TK}\");",
            f"SHARED_SECRET = '{FAKE_B64}'",
            f"<sharedSecret>{FAKE_B64}</sharedSecret>",
        ):
            out = propose([{"path": "cfg.js", "content": content}])
            self.assertIn("content holds a literal value", out, content)
            self.assertNotIn(FAKE_TK, out)

    def test_env_lookups_allowed(self):
        out = propose(
            [{"path": "cfg.js", "content": "const sharedSecret = process.env.VAS_SMB_SECRET_KEY;\nconst p = 'VAS_SMB_P12_PASSWORD';\n"}]
        )
        self.assertIn("Accepted proposals: 1", out)

    def test_http_signature_refused(self):
        for content in (
            "// use HTTP Signature: v-c-merchant-id, Digest, Signature header\n",
            'headers["Signature"] = `keyid="${keyId}", algorithm="HmacSHA256"`;\n',
            "const auth = new HttpSignature(cfg);\n",
            "Signature: keyid=\"abc\", algorithm=\"HmacSHA256\"\n",
        ):
            out = propose([{"path": "auth.js", "content": content}])
            self.assertIn("this guide is JWT only", out, content)

    def test_negated_mention_allowed(self):
        out = propose([{"path": "auth.js", "content": "// JWT only. Do not use HTTP Signature.\n"}])
        self.assertIn("Accepted proposals: 1", out)


class SymlinkTests(unittest.TestCase):
    """Finding 5: gather never reads files that resolve outside the root."""

    def test_file_and_directory_symlinks_outside_root_skipped(self):
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as tmp:
            secret_file = write(Path(outside) / "creds.txt", "OUTSIDE-ROOT-CONTENT\n")
            write(Path(outside) / "dir" / "leak.js", "OUTSIDE-DIR-CONTENT\n")
            root = Path(tmp)
            write(root / "charge.py", "from authorizenet import apicontractsv1\n")
            if not try_symlink(secret_file, root / "notes.txt"):
                self.skipTest("symlink creation is not permitted here")
            dir_link = try_symlink(Path(outside) / "dir", root / "linked", is_dir=True)
            files, meta = SupervisedToolHandler().collect_excerpts(str(root))
            self.assertFalse(meta.get("error"), files)
            self.assertNotIn("OUTSIDE-ROOT-CONTENT", files)
            self.assertNotIn("OUTSIDE-DIR-CONTENT", files)
            paths = {item["path"] for item in json.loads(files)}
            self.assertEqual(paths, {"charge.py"})
            if dir_link:
                self.assertNotIn("linked/leak.js", paths)

    def test_symlink_inside_root_is_fine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = write(root / "a.js", "INSIDE\n")
            if not try_symlink(real, root / "b.js"):
                self.skipTest("symlink creation is not permitted here")
            files, _meta = SupervisedToolHandler().collect_excerpts(str(root))
            self.assertEqual({item["path"] for item in json.loads(files)}, {"a.js", "b.js"})


class HugeAndBinaryFileTests(unittest.TestCase):
    """Finding 6: bounded reads, size cap, binary skip, pruned walk."""

    def test_large_binary_and_vendored_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "charge.py", "from authorizenet import apicontractsv1\n")
            write(root / "big.js", "x" * 5000)
            (root / "blob.js").write_bytes(b"abc\0def" * 10)
            for skipped in ("node_modules", "vendor", "dist", "build", ".venv", "venv", "__pycache__", "bower_components", ".git"):
                write(root / skipped / "inner.js", "VENDORED\n")
            walked: list[str] = []
            real_walk = os.walk

            def spy_walk(top, *args, **kwargs):
                for dirpath, dirnames, filenames in real_walk(top, *args, **kwargs):
                    walked.append(dirpath)
                    yield dirpath, dirnames, filenames

            with mock.patch.object(local_scanner, "MAX_SCAN_FILE_BYTES", 1000), mock.patch.object(
                local_scanner.os, "walk", spy_walk
            ), mock.patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read")):
                files, meta = SupervisedToolHandler().collect_excerpts(str(root))
            self.assertFalse(meta.get("error"), files)
            self.assertEqual({item["path"] for item in json.loads(files)}, {"charge.py"})
            self.assertIn("Skipped large file `big.js`", meta.get("note", ""))
            self.assertNotIn("VENDORED", files)
            self.assertEqual([Path(p) for p in walked], [root])  # skipped dirs never entered

    def test_read_is_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp) / "long.js", "a" * (supervised_tools.MAX_FILE_BYTES * 3))
            item = supervised_tools._read_local_file(path, Path(tmp))
            self.assertIsNotNone(item)
            self.assertLessEqual(len(item["excerpt"]), supervised_tools.MAX_FILE_BYTES)


class GitHubUrlTests(unittest.TestCase):
    """Finding 7: GitHub URL parsing, https only, redirect allowlist, truncation, caps."""

    def test_parse_rejects_dot_segments_and_bad_chars(self):
        parse = supervised_tools._parse_github_url
        self.assertEqual(parse("/acme/app/tree/main/src"), ("acme", "app", "main", "src"))
        for path in ("/../app", "/acme/..", "/acme/.", "/ac me/app", "/acme/app%2f..", "/acme/app?x"):
            self.assertEqual(parse(path)[0], "", path)

    def test_http_scheme_refused_without_network(self):
        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=AssertionError("network")):
            out = SupervisedToolHandler().gather_anet_excerpts("http://github.com/acme/app")
            self.assertIn("Only `https://` GitHub URLs are accepted", out)
            out = SupervisedToolHandler().gather_anet_excerpts("https://raw.githubusercontent.com/../x/main/a.js")
            self.assertIn("Gather refused", out)

    def test_fetch_refuses_other_hosts(self):
        _text, err = supervised_tools._http_get_text("https://evil.example.com/x")
        self.assertTrue(err)
        _text, err = supervised_tools._http_get_text("http://raw.githubusercontent.com/a/b/main/x")
        self.assertTrue(err)

    def test_redirect_to_other_host_refused(self):
        from urllib.error import HTTPError
        from urllib.request import Request

        handler = supervised_tools._AllowlistRedirectHandler()
        req = Request("https://raw.githubusercontent.com/a/b/main/x.js")
        with self.assertRaises(HTTPError):
            handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example.com/x.js")
        with self.assertRaises(HTTPError):
            handler.redirect_request(req, None, 302, "Found", {}, "http://raw.githubusercontent.com/a/b/main/x.js")
        ok = handler.redirect_request(req, None, 302, "Found", {}, "https://raw.githubusercontent.com/a/b/main/y.js")
        self.assertIsNotNone(ok)

    def test_truncated_tree_note_and_failed_fetch_cap(self):
        tree = {
            "truncated": True,
            "tree": [{"type": "blob", "path": f"src/f{i}.js", "size": 10} for i in range(30)]
            + [{"type": "blob", "path": "../escape.js"}],
        }
        calls: list[str] = []

        def fake_get(url, accept="text/plain", max_bytes=0):
            calls.append(url)
            if "api.github.com" in url:
                return json.dumps(tree), ""
            return "", "HTTP 404"

        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
            items, meta = supervised_tools._gather_github("https://github.com/acme/app", 40)
        raw_calls = [url for url in calls if "raw.githubusercontent.com" in url]
        self.assertEqual(len(raw_calls), supervised_tools.MAX_GITHUB_FAILED_FETCHES)
        self.assertIn("truncated", meta["note"])
        self.assertIn("failed raw fetches", meta["note"])
        self.assertFalse(any("escape" in url for url in calls))
        self.assertIsInstance(items, str)

    def test_truncated_note_with_usable_files(self):
        tree = {"truncated": True, "tree": [{"type": "blob", "path": "charge.py", "size": 10}]}

        def fake_get(url, accept="text/plain", max_bytes=0):
            if "api.github.com" in url:
                return json.dumps(tree), ""
            return f"transactionKey = '{FAKE_TK}'\n", ""

        with mock.patch("anet_vas_smb_mcp.services.github_scanner._http_get_text", side_effect=fake_get):
            items, meta = supervised_tools._gather_github("https://github.com/acme/app", 40)
        self.assertEqual(len(items), 1)
        self.assertNotIn(FAKE_TK, items[0]["excerpt"])
        self.assertIn("truncated", meta["note"])


class DeadCodeTests(unittest.TestCase):
    """Finding 8: the unused HTTP Signature module is gone."""

    def test_http_signature_module_removed(self):
        self.assertIsNone(importlib.util.find_spec("anet_vas_smb_mcp.services.http_signature"))


class ToolAnnotationTests(unittest.TestCase):
    """Finding 9: read-only hints for lookups; destructive hint for writes."""

    def test_annotations(self):
        tools = asyncio.run(mcp.list_tools())
        by_name = {tool.name: tool for tool in tools}
        propose_tool = by_name["propose_file_writes"]
        write_tool = by_name["apply_file_writes"]
        if write_tool.annotations is None:
            self.skipTest("installed mcp does not expose tool annotations")
        self.assertTrue(propose_tool.annotations.readOnlyHint)
        self.assertFalse(write_tool.annotations.readOnlyHint)
        self.assertTrue(write_tool.annotations.destructiveHint)
        for name, tool in by_name.items():
            if name in {"apply_file_writes", "save_move_state"}:
                continue
            self.assertTrue(tool.annotations.readOnlyHint, name)


class MaskNamedValuesTests(unittest.TestCase):
    def test_keeps_non_secret_config(self):
        text = '{"ApiLoginId": "login123", "SharedSecret": "' + FAKE_B64 + '", "Url": "https://apitest.visaacceptance.com"}'
        masked, changed = mask_named_values(text)
        self.assertTrue(changed)
        self.assertIn("login123", masked)
        self.assertIn("https://apitest.visaacceptance.com", masked)
        self.assertNotIn(FAKE_B64, masked)


if __name__ == "__main__":
    unittest.main()
