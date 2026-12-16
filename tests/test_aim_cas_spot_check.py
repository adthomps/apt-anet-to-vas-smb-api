"""AIM CAS spot-check example stays placeholder-only and CAS-only."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "aim-cas-spot-check"
SCRIPT = ROOT / "scripts" / "spot_check_aim_cas.py"
CAS_HOST = "https://apitest.visaacceptance.com"
PRODUCTION_HOST = "https://api.visaacceptance.com"
SECRETISH = ("begin private", "begin rsa", "-----begin", "sk_live")

SCAN_NAMES = (
    "placeholders.json",
    "retired-aim-request.json",
    "request.payment.json",
    "headers.http-signature.json",
    "headers.jwt.json",
    "response.success.json",
    "response.declined.json",
    "README.md",
)


def _example_blob() -> str:
    return "\n".join(
        (EXAMPLE / name).read_text(encoding="utf-8") for name in SCAN_NAMES
    )


class AimCasSpotCheckTests(unittest.TestCase):
    def test_example_files_exist(self) -> None:
        for name in SCAN_NAMES:
            self.assertTrue((EXAMPLE / name).is_file(), name)
        self.assertTrue(SCRIPT.is_file())

    def test_committed_example_is_placeholder_only(self) -> None:
        catalog = json.loads((EXAMPLE / "placeholders.json").read_text(encoding="utf-8"))
        blob = _example_blob()
        for token in catalog["adam_must_replace"] + catalog["local_signing_placeholders"]:
            self.assertIn(token, blob, token)
        lowered = blob.lower()
        for marker in SECRETISH:
            self.assertNotIn(marker, lowered)
        self.assertNotIn("4111111111111111", blob)
        request = json.loads((EXAMPLE / "request.payment.json").read_text(encoding="utf-8"))
        self.assertEqual(request["paymentInformation"]["card"]["number"], "<CARD_NUMBER>")

    def test_example_is_cas_only(self) -> None:
        blob = _example_blob()
        self.assertIn(CAS_HOST, blob)
        self.assertNotIn(PRODUCTION_HOST, blob)
        headers = json.loads(
            (EXAMPLE / "headers.http-signature.json").read_text(encoding="utf-8")
        )
        self.assertEqual(headers["url"], f"{CAS_HOST}/pts/v2/payments")
        self.assertEqual(headers["headers"]["host"], "apitest.visaacceptance.com")
        self.assertIn("v-c-date", headers["headers"])
        self.assertNotIn("date", {key.lower() for key in headers["headers"]})
        jwt = json.loads((EXAMPLE / "headers.jwt.json").read_text(encoding="utf-8"))
        self.assertEqual(jwt["headers"]["host"], "apitest.visaacceptance.com")
        self.assertEqual(jwt["jwt_claims"]["request-host"], "apitest.visaacceptance.com")

    def test_walkthrough_covers_required_topics(self) -> None:
        readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
        for needle in (
            "x_login",
            "x_tran_key",
            "x_fp_hash",
            "POST https://apitest.visaacceptance.com/pts/v2/payments",
            "v-c-date",
            "JWT alternative",
            "AUTHORIZED",
            "DECLINED",
            "<VAS_SMB_MERCHANT_ID>",
            "<VAS_SMB_SECRET_KEY>",
            "<CARD_NUMBER>",
        ):
            self.assertIn(needle, readme, needle)

    def test_gate_fails_while_placeholders_remain(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        combined = proc.stdout + proc.stderr
        self.assertIn("FAIL: placeholders are still present", combined)
        self.assertIn("<VAS_SMB_MERCHANT_ID>", combined)
        self.assertIn("<CARD_NUMBER>", combined)
        self.assertIn("No live request was sent.", combined)

    def test_gate_refuses_live_send(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--send"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        combined = proc.stdout + proc.stderr
        self.assertIn("live CAS send is disabled", combined)
        self.assertIn("No live request was sent.", combined)

    def test_filled_local_copy_passes_gate_without_sending(self) -> None:
        catalog = json.loads((EXAMPLE / "placeholders.json").read_text(encoding="utf-8"))
        replacements = {
            token: "LOCAL-" + token.strip("<>")
            for token in catalog["adam_must_replace"] + catalog["local_signing_placeholders"]
        }
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name in SCAN_NAMES:
                shutil.copy2(EXAMPLE / name, dest / name)
                text = (dest / name).read_text(encoding="utf-8")
                for token, value in replacements.items():
                    text = text.replace(token, value)
                (dest / name).write_text(text, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--dir", str(dest)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            combined = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, combined)
            self.assertIn("PASS:", combined)
            self.assertIn("No live request was sent.", combined)
            self.assertNotIn(PRODUCTION_HOST, combined)

    def test_script_has_no_http_client(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        for needle in ("urllib", "requests", "http.client", "http.client"):
            self.assertNotIn(needle, source)


if __name__ == "__main__":
    unittest.main()
