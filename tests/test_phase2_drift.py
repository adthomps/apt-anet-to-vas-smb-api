"""Phase 2: workflow parity, catalog schemas, skill mirrors, and packaging."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from anet_vas_smb_mcp.config.schemas import CATALOG_MODELS, RETIRED_PATHS  # noqa: E402
from anet_vas_smb_mcp.prompts.guidance import OVERVIEW, WORKFLOW_PROMPT  # noqa: E402
from anet_vas_smb_mcp.utils.catalog import (  # noqa: E402
    load_api_catalog,
    load_catalog_endpoints,
    load_guidance_catalog,
    load_move_catalog,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts, PortalUrls  # noqa: E402
from anet_vas_smb_mcp.utils.skill_files import read_skill_text  # noqa: E402
from anet_vas_smb_mcp.utils.skill_gates import GATHER_TO_CHECK_TOOLS  # noqa: E402
from anet_vas_smb_mcp.utils.workflow import CANONICAL_STEPS, CATALOG_WORKFLOW  # noqa: E402


def _ordered_tools(text: str, names: tuple[str, ...]) -> list[str]:
    found: list[tuple[int, str]] = []
    for name in names:
        at = text.find(f"`{name}`")
        if at >= 0:
            found.append((at, name))
    found.sort()
    return [name for _, name in found]


class WorkflowParityTests(unittest.TestCase):
    def test_surfaces_share_canonical_tool_order(self) -> None:
        skill = read_skill_text()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        catalog = load_guidance_catalog()
        overview = OVERVIEW.split("## Recommended assistant workflow (required)", 1)[1]
        self.assertEqual(catalog.get("workflow"), list(CATALOG_WORKFLOW))
        for label, text in (
            ("skill", skill),
            ("prompt", WORKFLOW_PROMPT),
            ("overview", overview),
            ("readme", readme.split("Required assistant order:", 1)[1]),
        ):
            ordered = _ordered_tools(text, CANONICAL_STEPS)
            expected = [name for name in CANONICAL_STEPS if name in ordered]
            self.assertEqual(ordered, expected, label)
            self.assertIn("draft_move_plan", ordered, label)
            self.assertIn("get_move_checklist", ordered, label)
            self.assertLess(text.index("`draft_move_plan`"), text.index("`get_move_checklist`"), label)
        self.assertLess(WORKFLOW_PROMPT.index("questionnaire"), WORKFLOW_PROMPT.index("`map_anet_concept`"))
        self.assertLess(WORKFLOW_PROMPT.index("`map_anet_concept`"), WORKFLOW_PROMPT.index("`draft_move_plan`"))
        self.assertLess(WORKFLOW_PROMPT.index("`draft_move_plan`"), WORKFLOW_PROMPT.index("`get_field_map`"))
        self.assertLess(skill.index("`draft_move_plan`"), skill.index("`get_move_checklist`"))

    def test_skill_gates_follow_canonical_required_tools(self) -> None:
        required = [name for name in GATHER_TO_CHECK_TOOLS if name != "get_guidance_identity"]
        catalog_required = [name for name in CATALOG_WORKFLOW if name != "get_guidance_identity"]
        self.assertEqual(required, catalog_required)


class CatalogSchemaTests(unittest.TestCase):
    def test_bundled_catalogs_validate(self) -> None:
        loaders = {
            "api_catalog.json": load_api_catalog,
            "catalog_endpoints.json": load_catalog_endpoints,
            "guidance_catalog.json": load_guidance_catalog,
            "move_catalog.json": load_move_catalog,
        }
        for name, loader in loaders.items():
            data = loader()
            CATALOG_MODELS[name].model_validate(data)
            blob = json.dumps(data)
            for path in RETIRED_PATHS:
                if name == "guidance_catalog.json":
                    self.assertNotIn(f'"path": "{path}"', blob, path)
            self.assertNotIn("Adam", blob)
            self.assertNotIn("developer.cas.visaacceptance.com", blob)

    def test_catalog_loads_are_independent_copies(self) -> None:
        first = load_api_catalog()
        first["product"] = "mutated"
        second = load_api_catalog()
        self.assertNotEqual(second.get("product"), "mutated")

    def test_canonical_hosts_and_portals(self) -> None:
        self.assertEqual(ApiHosts.VAS_CAS, "https://apitest.visaacceptance.com")
        self.assertEqual(PortalUrls.SANDBOX, "https://cte.acceptance.visa.com/")
        self.assertEqual(PortalUrls.PRODUCTION, "https://acceptance.visa.com/")


class SkillMirrorTests(unittest.TestCase):
    def test_sync_skills_check_passes(self) -> None:
        import subprocess

        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync_skills.py"), "--check"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PackagingTests(unittest.TestCase):
    def test_version_comes_from_package_metadata(self) -> None:
        from anet_vas_smb_mcp import __version__

        self.assertTrue(__version__)
        init_text = (SRC / "anet_vas_smb_mcp" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("importlib.metadata", init_text)

    def test_requirements_txt_removed(self) -> None:
        self.assertFalse((ROOT / "requirements.txt").exists())


if __name__ == "__main__":
    unittest.main()
