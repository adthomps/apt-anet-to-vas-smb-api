"""Round-3 security regressions: JSON secrets, HTTP path oracle, bounded reads."""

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

from anet_vas_smb_mcp import server  # noqa: E402
from anet_vas_smb_mcp.server import apply_file_writes  # noqa: E402
from anet_vas_smb_mcp.services.move_state import MAX_STATE_BYTES, load_move_state  # noqa: E402
from anet_vas_smb_mcp.services.session_store import _session_token  # noqa: E402
from anet_vas_smb_mcp.tools.offline_tools import (  # noqa: E402
    inspect_jwt_structure,
    inspect_uc_capture_context,
    validate_request_payload,
)
from anet_vas_smb_mcp.utils.runtime_flags import set_read_only_http  # noqa: E402
from anet_vas_smb_mcp.utils.tool_result import tool_text  # noqa: E402

PEM = (
    "-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7\n"
    "-----END PRIVATE KEY-----"
)
B64_SECRET = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo="
HEX_SECRET = "0123456789abcdef0123456789abcdef"
SIM_FILES = json.dumps(
    [
        {
            "path": "checkout.html",
            "excerpt": (
                "x_login x_fp_hash x_fp_sequence x_amount "
                "https://secure.authorize.net/gateway/transact.dll"
            ),
        }
    ]
)
READY_ANSWERS = json.dumps(
    {
        "product": "SIM",
        "environment": "sandbox",
        "language": "javascript",
        "jwt_form": "shared_secret",
        "origin": "https://shop.example",
    }
)


class _RootsSession:
    def __init__(self, root: str) -> None:
        self.root = root

    def check_client_capability(self, caps: object) -> bool:
        roots = getattr(caps, "roots", None)
        elicit = getattr(caps, "elicitation", None)
        return bool(roots) or bool(elicit)

    async def list_roots(self) -> object:
        root = type("Root", (), {"uri": self.root})()
        return type("Listed", (), {"roots": [root]})()


class _Ctx:
    def __init__(self, root: str) -> None:
        self.session = _RootsSession(root)

    async def elicit(self, message: str = "", schema: object = None) -> object:
        return type("Result", (), {"action": "decline", "data": None})()


class JsonSecretTests(unittest.TestCase):
    def test_pem_and_blobs_under_arbitrary_keys_are_refused(self) -> None:
        pem_payload = json.dumps({"note": PEM})
        blob_payload = json.dumps({"note": B64_SECRET})
        hex_payload = json.dumps({"note": HEX_SECRET})
        for tool, args in (
            (validate_request_payload, ("POST /pts/v2/payments", pem_payload)),
            (validate_request_payload, ("POST /pts/v2/payments", blob_payload)),
            (validate_request_payload, ("POST /pts/v2/payments", hex_payload)),
        ):
            reply = tool(*args)
            self.assertIn("Check refused", reply)
            self.assertNotIn("BEGIN PRIVATE KEY", reply)
            self.assertNotIn(B64_SECRET, reply)
            self.assertNotIn(HEX_SECRET, reply)
        jwt = inspect_jwt_structure(
            json.dumps({"alg": "HS256", "note": PEM}),
            json.dumps({"iss": "merchant"}),
        )
        self.assertIn("Check refused", jwt)
        self.assertNotIn("BEGIN PRIVATE KEY", jwt)
        capture = inspect_uc_capture_context(json.dumps({"note": B64_SECRET, "exp": 9999999999}))
        self.assertIn("Check refused", capture)
        self.assertNotIn(B64_SECRET, capture)

    def test_encoded_fields_still_pass(self) -> None:
        mle = validate_request_payload(
            "POST /pts/v2/payments",
            json.dumps({"encryptedRequest": "aaa.bbb.ccc.ddd.eee"}),
        )
        self.assertNotIn("Check refused", mle)
        digest = inspect_jwt_structure(
            json.dumps({"alg": "HS256", "kid": "placeholder"}),
            json.dumps(
                {
                    "digest": "SHA-256=abcdefghijklmnopqrstuvwxyz012345",
                    "request-method": "GET",
                }
            ),
        )
        self.assertNotIn("Check refused", digest)
        capture = inspect_uc_capture_context(
            json.dumps(
                {
                    "exp": 9999999999,
                    "jti": "placeholder-jti-value",
                    "ctx": [{"data": {"clientLibraryIntegrity": "sha384-abcdefghijklmnopqrstuvwxyz012345"}}],
                }
            )
        )
        self.assertNotIn("Check refused", capture)


class HttpSourceOracleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous = server.READ_ONLY_HTTP
        server.READ_ONLY_HTTP = True
        set_read_only_http(True)

    def tearDown(self) -> None:
        server.READ_ONLY_HTTP = self.previous
        set_read_only_http(self.previous)

    def test_http_source_check_does_not_stat_the_host(self) -> None:
        with mock.patch.object(Path, "exists", side_effect=AssertionError("Path.exists")):
            self.assertTrue(server._http_source_allowed("tests/fixtures"))
            self.assertTrue(server._http_source_allowed("nonexistent999/repo999"))
            self.assertFalse(server._http_source_allowed("/tmp/not-a-github-source"))
            self.assertEqual(
                server._http_source_allowed("tests/fixtures"),
                server._http_source_allowed("nonexistent999/repo999"),
            )


class BoundedReadTests(unittest.TestCase):
    def test_move_state_reads_at_most_cap_plus_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ANET_MOVE_STATE.json"
            path.write_bytes(b"{" + b"a" * (MAX_STATE_BYTES + 50))
            seen: list[int] = []
            real_open = Path.open

            def tracking_open(self: Path, *args: object, **kwargs: object):
                handle = real_open(self, *args, **kwargs)
                real_read = handle.read

                def read(size: int = -1) -> bytes:
                    seen.append(size)
                    return real_read(size)

                handle.read = read  # type: ignore[method-assign]
                return handle

            with mock.patch.object(Path, "open", tracking_open):
                reply = load_move_state(root=tmp)
            self.assertIn("64 KB", reply)
            self.assertEqual(seen, [MAX_STATE_BYTES + 1])


class ApplyRootTests(unittest.TestCase):
    def test_apply_does_not_diff_an_outside_root(self) -> None:
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as outside:
            marker = Path(outside) / "pay.js"
            marker.write_text("outside-secret-marker\n", encoding="utf-8")
            applied = asyncio.run(
                apply_file_writes(
                    proposals=json.dumps([{"path": "pay.js", "content": "const x = 1;\n"}]),
                    files=SIM_FILES,
                    answers=READY_ANSWERS,
                    root=outside,
                    ctx=_Ctx(workspace),  # type: ignore[arg-type]
                )
            )
            text = tool_text(applied)
            self.assertIn("workspace roots", text)
            self.assertNotIn("outside-secret-marker", text)


class SessionKeyTests(unittest.TestCase):
    def test_sequential_sessions_do_not_share_a_key(self) -> None:
        first = type("Session", (), {})()
        first_key = _session_token(first)
        del first
        second = type("Session", (), {})()
        second_key = _session_token(second)
        self.assertNotEqual(first_key, second_key)
        self.assertEqual(len(first_key), 32)
        self.assertEqual(_session_token(second), second_key)
