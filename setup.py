"""Build hook: bundle the repo-level skill folder into the wheel.

`skills/anet-to-vas-smb-move/` stays the single source of truth in the repo.
At build time it is copied to `anet_vas_smb_mcp/bundled_skills/` so an
installed package (pipx, uvx, pip) can serve the same skill text and MCP
resources without a checkout.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent
SKILLS = ROOT / "skills"


class BuildWithSkills(build_py):
    def run(self) -> None:
        super().run()
        if not SKILLS.is_dir():
            return
        target = Path(self.build_lib) / "anet_vas_smb_mcp" / "bundled_skills"
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(SKILLS, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


setup(cmdclass={"build_py": BuildWithSkills})
