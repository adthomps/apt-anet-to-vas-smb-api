#!/usr/bin/env python3
"""Copy skills/anet-to-vas-smb-move/ into the client skill trees.

Maintainers edit only the repo-level skills/ tree. --check fails when a mirror
drifts. Run it locally; this repository does not run GitHub Actions.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "skills" / "anet-to-vas-smb-move"
MIRRORS = (
    ROOT / ".agents" / "skills" / "anet-to-vas-smb-move",
    ROOT / ".claude" / "skills" / "anet-to-vas-smb-move",
    ROOT / ".github" / "skills" / "anet-to-vas-smb-move",
)


def _files(root: Path) -> dict[str, Path]:
    if not root.is_dir():
        return {}
    return {
        str(path.relative_to(root)).replace("\\", "/"): path
        for path in root.rglob("*")
        if path.is_file()
    }


def drift() -> list[str]:
    problems: list[str] = []
    source_files = _files(SOURCE)
    if not source_files:
        return [f"missing source skill tree: {SOURCE}"]
    for mirror in MIRRORS:
        mirror_files = _files(mirror)
        for rel, src in source_files.items():
            dest = mirror / rel
            if rel not in mirror_files:
                problems.append(f"missing {dest.relative_to(ROOT)}")
            elif not filecmp.cmp(src, dest, shallow=False):
                problems.append(f"differs {dest.relative_to(ROOT)}")
        for rel in sorted(set(mirror_files) - set(source_files)):
            problems.append(f"extra {(mirror / rel).relative_to(ROOT)}")
    return problems


def sync() -> None:
    for mirror in MIRRORS:
        if mirror.exists():
            shutil.rmtree(mirror)
        shutil.copytree(SOURCE, mirror)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail when a mirror drifts")
    args = parser.parse_args(argv)
    if args.check:
        problems = drift()
        if problems:
            print("Skill mirrors drifted from skills/anet-to-vas-smb-move/:")
            for item in problems:
                print(f"- {item}")
            print("Run: python scripts/sync_skills.py")
            return 1
        print("Skill mirrors match skills/anet-to-vas-smb-move/.")
        return 0
    sync()
    print("Synced skills/anet-to-vas-smb-move/ to .agents, .claude, and .github.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
