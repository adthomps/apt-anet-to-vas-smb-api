"""Identity stamps the checkout package version. No network, no payment."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler  # noqa: E402


class IdentityStampTests(unittest.TestCase):
    def test_checkout_identity_stamps_pyproject_version(self) -> None:
        identity = InventoryToolHandler().get_guidance_identity()
        self.assertIn("Package version: `0.8.0`", identity)
        self.assertIn("JWT only", identity)

    def test_identity_warns_when_installed_metadata_disagrees(self) -> None:
        with mock.patch("anet_vas_smb_mcp.tools.inventory_tools.INSTALLED_VERSION", "0.7.0"):
            with mock.patch("anet_vas_smb_mcp.tools.inventory_tools.CHECKOUT_VERSION", "0.8.0"):
                identity = InventoryToolHandler().get_guidance_identity()
        self.assertIn("Installed metadata version `0.7.0` disagrees", identity)
        self.assertIn("Reload the checkout server", identity)


if __name__ == "__main__":
    unittest.main()
