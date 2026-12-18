#!/usr/bin/env python3
"""Fail if a built wheel or sdist is missing the skill, its references, or a catalog."""

from __future__ import annotations

import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "anet-to-vas-smb-move"
CATALOGS = sorted(p.name for p in (ROOT / "src" / "anet_vas_smb_mcp" / "config").glob("*.json"))


def expected_skill_files() -> list[str]:
    return sorted(str(p.relative_to(SKILL)).replace("\\", "/") for p in SKILL.rglob("*.md"))


def check_wheel(path: Path) -> list[str]:
    names = set(zipfile.ZipFile(path).namelist())
    missing = [
        f"anet_vas_smb_mcp/bundled_skills/anet-to-vas-smb-move/{rel}"
        for rel in expected_skill_files()
        if f"anet_vas_smb_mcp/bundled_skills/anet-to-vas-smb-move/{rel}" not in names
    ]
    missing += [f"anet_vas_smb_mcp/config/{c}" for c in CATALOGS if f"anet_vas_smb_mcp/config/{c}" not in names]
    return missing


def check_sdist(path: Path) -> list[str]:
    with tarfile.open(path) as tar:
        names = {"/".join(n.split("/")[1:]) for n in tar.getnames()}
    missing = [f"skills/anet-to-vas-smb-move/{rel}" for rel in expected_skill_files() if f"skills/anet-to-vas-smb-move/{rel}" not in names]
    missing += [f"src/anet_vas_smb_mcp/config/{c}" for c in CATALOGS if f"src/anet_vas_smb_mcp/config/{c}" not in names]
    for needed in ("setup.py", "pyproject.toml"):
        if needed not in names:
            missing.append(needed)
    return missing


def main(argv: list[str]) -> int:
    dist = Path(argv[1] if len(argv) > 1 else "dist")
    wheels = sorted(dist.glob("*.whl"))
    sdists = sorted(dist.glob("*.tar.gz"))
    if not wheels or not sdists:
        print(f"Expected a wheel and an sdist in {dist}")
        return 1
    failed = False
    for wheel in wheels:
        missing = check_wheel(wheel)
        print(f"{wheel.name}: {'ok' if not missing else 'missing ' + ', '.join(missing)}")
        failed |= bool(missing)
    for sdist in sdists:
        missing = check_sdist(sdist)
        print(f"{sdist.name}: {'ok' if not missing else 'missing ' + ', '.join(missing)}")
        failed |= bool(missing)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
