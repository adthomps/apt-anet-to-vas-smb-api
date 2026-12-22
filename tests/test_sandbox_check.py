"""Opt-in Sandbox credential check (stdlib unittest).

No real network: every test patches the single network seam
``sandbox_check.urlopen``. Refusal tests make that seam fail if it is called.
"""

from __future__ import annotations

import base64
import email.utils
import hashlib
import hmac
import io
import json
import os
import sys
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from anet_vas_smb_mcp.config.settings import load_settings  # noqa: E402
from anet_vas_smb_mcp.services import sandbox_check  # noqa: E402

SECRET_RAW = b"0123456789abcdef0123456789abcdef"
SECRET_B64 = base64.b64encode(SECRET_RAW).decode("ascii")
KEY_ID = "1b2c3d4e-5f60-4718-9abc-def012345678"
MERCHANT = "smbtestmerchant01"

BASE_ENV = {
    "VAS_SMB_MERCHANT_ID": MERCHANT,
    "VAS_SMB_API_KEY_ID": KEY_ID,
    "VAS_SMB_SECRET_KEY": SECRET_B64,
    "VAS_SMB_AUTH_MODE": "shared_secret",
    "VAS_SMB_RUN_ENVIRONMENT": "",
    "VAS_SMB_P12_PATH": "",
    "VAS_SMB_P12_PASSWORD": "",
}


def _fail_if_called(*_args, **_kwargs):
    raise AssertionError("network seam must not be called")


class _FakeResponse:
    def __init__(self, status: int, headers: dict[str, str], body: bytes) -> None:
        self.status = status
        self.headers = headers
        self._body = io.BytesIO(body)

    def getcode(self) -> int:
        return self.status

    def read(self, n: int = -1) -> bytes:
        return self._body.read(n)

    def close(self) -> None:
        pass


def _http_error(code: int, headers: dict[str, str], body: bytes) -> urllib.error.HTTPError:
    msg = Message()
    for key, value in headers.items():
        msg[key] = value
    return urllib.error.HTTPError(
        sandbox_check.SANDBOX_HOST + sandbox_check.CHECK_PATH, code, "err", msg, io.BytesIO(body)
    )


class SandboxCheckTests(unittest.TestCase):
    def run_tool(self, env: dict[str, str] | None = None, **kwargs) -> str:
        merged = dict(BASE_ENV)
        merged.update(env or {})
        with mock.patch.dict(os.environ, merged, clear=False):
            return sandbox_check.run_sandbox_check(load_settings(), **kwargs)

    def assert_no_secret(self, text: str) -> None:
        self.assertNotIn(SECRET_B64, text)
        self.assertNotIn(KEY_ID, text)
        self.assertNotIn(MERCHANT, text)
        self.assertNotIn("Bearer", text)

    # --- refusals: never touch the network ------------------------------------------------

    def test_refuses_without_confirm(self) -> None:
        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            for confirm in ("", "no", "maybe"):
                out = self.run_tool(confirm=confirm)
                self.assertIn("REFUSED (no network call made)", out)
                self.assertIn('confirm="yes"', out)
                self.assert_no_secret(out)

    def test_script_refuses_without_confirm(self) -> None:
        import subprocess

        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            completed = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "verify_sandbox_credentials.py")],
                check=False,
                capture_output=True,
                text=True,
                env={**os.environ, **BASE_ENV},
            )
        self.assertEqual(completed.returncode, 0)
        self.assertIn("REFUSED (no network call made)", completed.stdout)
        self.assertIn("--confirm yes", completed.stdout)
        self.assert_no_secret(completed.stdout)

    def test_refuses_production_argument(self) -> None:
        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            for env in ("production", "live", "https://api.visaacceptance.com", "https://evil.example"):
                out = self.run_tool(confirm="yes", environment=env)
                self.assertIn("REFUSED", out)
                self.assertIn("never called", out)

    def test_refuses_host_override_by_env(self) -> None:
        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            for host in (
                "https://api.visaacceptance.com",
                "https://apitest.authorize.net/xml/v1/request.api",
                "https://example.com",
            ):
                out = self.run_tool({"VAS_SMB_RUN_ENVIRONMENT": host}, confirm="yes")
                self.assertIn("REFUSED", out)
                self.assertIn("cannot be overridden", out)

    def test_missing_env_vars(self) -> None:
        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            out = self.run_tool(
                {"VAS_SMB_MERCHANT_ID": "", "VAS_SMB_SECRET_KEY": "", "VAS_SMB_AUTH_MODE": "jwt"},
                confirm="yes",
            )
        self.assertIn("REFUSED", out)
        self.assertIn("VAS_SMB_MERCHANT_ID", out)
        self.assertIn("VAS_SMB_SECRET_KEY", out)

    def test_p12_form_not_supported_yet(self) -> None:
        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            out = self.run_tool(
                {"VAS_SMB_SECRET_KEY": "", "VAS_SMB_P12_PATH": "C:\\keys\\x.p12", "VAS_SMB_AUTH_MODE": "p12"},
                confirm="yes",
            )
        self.assertIn("not supported in this check yet", out)
        self.assertNotIn("x.p12", out)

    def test_non_base64_secret_refused_locally(self) -> None:
        with mock.patch.object(sandbox_check, "urlopen", _fail_if_called):
            out = self.run_tool({"VAS_SMB_SECRET_KEY": "not base64 !!"}, confirm="yes")
        self.assertIn("not valid Base64", out)
        self.assertNotIn("not base64 !!", out)

    # --- network paths (mocked) -----------------------------------------------------------

    def test_pass_on_200_and_request_shape(self) -> None:
        captured = {}

        def fake(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return _FakeResponse(200, {"v-c-correlation-id": "corr-123"}, b'{"reportDefinitions":[]}')

        with mock.patch.object(sandbox_check, "urlopen", fake):
            out = self.run_tool(confirm="yes")
        self.assertIn("Result: PASS", out)
        self.assertIn("corr-123", out)
        self.assertIn(sandbox_check.ENDPOINT_DOC_URL, out)
        self.assert_no_secret(out)

        req = captured["request"]
        self.assertEqual(req.get_method(), "GET")
        self.assertEqual(req.full_url, "https://apitest.visaacceptance.com/reporting/v3/report-definitions")
        self.assertIsNone(req.data)
        self.assertNotIn("/pts/", req.full_url)
        self.assertLessEqual(captured["timeout"], 15)

        token = req.get_header("Authorization").split(" ", 1)[1]
        header_b64, claims_b64, sig_b64 = token.split(".")
        pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
        header = json.loads(base64.urlsafe_b64decode(pad(header_b64)))
        claims = json.loads(base64.urlsafe_b64decode(pad(claims_b64)))
        self.assertEqual(header, {"alg": "HS256", "typ": "JWT", "kid": KEY_ID})
        self.assertEqual(claims["iss"], MERCHANT)
        self.assertEqual(claims["v-c-merchant-id"], MERCHANT)
        self.assertEqual(claims["request-method"], "get")
        self.assertEqual(claims["request-host"], "apitest.visaacceptance.com")
        self.assertEqual(claims["request-resource-path"], "/reporting/v3/report-definitions")
        self.assertEqual(claims["v-c-jwt-version"], "2")
        self.assertLessEqual(claims["exp"] - claims["iat"], 120)
        self.assertNotIn("digest", claims)
        expected = hmac.new(
            SECRET_RAW, f"{header_b64}.{claims_b64}".encode("ascii"), hashlib.sha256
        ).digest()
        self.assertEqual(base64.urlsafe_b64decode(pad(sig_b64)), expected)
        for name in ("Signature", "Digest", "V-c-date", "V-c-merchant-id"):
            self.assertIsNone(req.get_header(name))

    def test_401_diagnosis_with_clock_skew(self) -> None:
        server_date = email.utils.formatdate(1_000_000_000 - 600, usegmt=True)

        def fake(request, timeout):
            raise _http_error(
                401,
                {"Date": server_date, "v-c-correlation-id": "corr-401"},
                b'{"response":{"rmsg":"Authentication Failed"}}',
            )

        merged = dict(BASE_ENV)
        with mock.patch.dict(os.environ, merged, clear=False), mock.patch.object(
            sandbox_check, "urlopen", fake
        ):
            out = sandbox_check.run_sandbox_check(load_settings(), confirm="yes", clock=lambda: 1_000_000_000.0)
        self.assertIn("HTTP 401", out)
        self.assertIn("Clock skew", out)
        self.assertIn("600s ahead of", out)
        self.assertIn("Wrong kid", out)
        self.assertIn("Wrong iss", out)
        self.assertIn("corr-401", out)
        self.assertIn("Authentication Failed", out)
        self.assert_no_secret(out)

    def test_401_kid_iss_swapped_heuristic(self) -> None:
        def fake(request, timeout):
            raise _http_error(401, {}, b"")

        with mock.patch.object(sandbox_check, "urlopen", fake):
            out = self.run_tool(
                {"VAS_SMB_MERCHANT_ID": KEY_ID, "VAS_SMB_API_KEY_ID": MERCHANT}, confirm="yes"
            )
        self.assertIn("may be swapped", out)
        self.assertNotIn("Clock skew", out)
        self.assert_no_secret(out)

    def test_403_product_not_enabled(self) -> None:
        def fake(request, timeout):
            raise _http_error(403, {}, b'{"message":"Forbidden"}')

        with mock.patch.object(sandbox_check, "urlopen", fake):
            out = self.run_tool(confirm="yes")
        self.assertIn("HTTP 403", out)
        self.assertIn("not enabled", out)

    def test_network_error(self) -> None:
        def fake(request, timeout):
            raise urllib.error.URLError("timed out")

        with mock.patch.object(sandbox_check, "urlopen", fake):
            out = self.run_tool(confirm="yes")
        self.assertIn("network error", out)
        self.assertIn("timed out", out)

    def test_secret_echoed_in_body_is_scrubbed(self) -> None:
        def fake(request, timeout):
            raise _http_error(400, {}, ("echo " + SECRET_B64).encode("ascii"))

        with mock.patch.object(sandbox_check, "urlopen", fake):
            out = self.run_tool(confirm="yes")
        self.assertIn("[redacted]", out)
        self.assert_no_secret(out)

    def test_redirects_are_not_followed(self) -> None:
        handler = sandbox_check._NoRedirect()  # noqa: SLF001
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "https://api.visaacceptance.com/"))

    def test_mcp_does_not_register_authenticated_vas_tools(self) -> None:
        from anet_vas_smb_mcp.server import mcp

        tools = mcp._tool_manager._tools  # noqa: SLF001
        for name in (
            "verify_sandbox_credentials",
            "ping_environment",
            "check_credential_status",
        ):
            self.assertNotIn(name, tools)

    def test_mcp_server_does_not_import_sandbox_check(self) -> None:
        server = (ROOT / "src" / "anet_vas_smb_mcp" / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("sandbox_check", server)
        self.assertNotIn("live_api_tools", server)
        self.assertFalse((ROOT / "src" / "anet_vas_smb_mcp" / "tools" / "live_api_tools.py").exists())


if __name__ == "__main__":
    unittest.main()
