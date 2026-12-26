#!/usr/bin/env python3
"""Run the project's checks locally. This replaces the former GitHub Actions workflows.

    python scripts/check.py setup     create .venv and install the dev tools
    python scripts/check.py test      unit tests with coverage, smoke, offline eval
    python scripts/check.py lint      skill mirrors, ruff, mypy, pip-audit
    python scripts/check.py package   build into dist/, then test the installed wheel
    python scripts/check.py           test, lint, and package

Every step runs even when an earlier one fails, except where a later step needs
the earlier result. The exit code is non-zero if anything failed. pip-audit,
setup, and package use the network to reach PyPI. No payment is sent.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BIN = "Scripts" if os.name == "nt" else "bin"
EXE = ".exe" if os.name == "nt" else ""
COVERAGE_FLOOR = "80"

results: list[tuple[str, bool, float]] = []


def run(name: str, cmd: list[str], cwd: Path = ROOT, env: dict[str, str] | None = None) -> bool:
    print(f"\n=== {name}", flush=True)
    start = time.monotonic()
    try:
        ok = subprocess.run(cmd, cwd=cwd, env=env).returncode == 0
    except OSError as exc:
        print(f"Could not start {cmd[0]}: {exc}", flush=True)
        ok = False
    results.append((name, ok, time.monotonic() - start))
    return ok


def python(name: str, *args: str) -> bool:
    return run(name, [sys.executable, *args])


def setup() -> None:
    target = ROOT / ".venv"
    exe = target / BIN / f"python{EXE}"
    if not exe.is_file():
        print(f"Creating {target}", flush=True)
        venv.create(target, with_pip=True)
    if run("Upgrade pip", [str(exe), "-m", "pip", "install", "--upgrade", "pip"]):
        run("Install project and dev tools", [str(exe), "-m", "pip", "install", "-e", ".[dev]"])


def test() -> None:
    python("Unit tests", "-m", "coverage", "run", "-m", "unittest", "discover", "-s", "tests")
    python("Coverage", "-m", "coverage", "report", f"--fail-under={COVERAGE_FLOOR}")
    python("Smoke", "scripts/smoke_mcp_tools.py")
    python("Eval", "-m", "tests.eval.run", "--report", "eval.json", "--baseline", "tests/eval/baseline.json")


def lint() -> None:
    python("Skill mirrors", "scripts/sync_skills.py", "--check")
    python("Ruff", "-m", "ruff", "check", "src", "tests", "scripts")
    python("Mypy", "-m", "mypy", "src")
    python("Pip audit", "-m", "pip_audit", "--skip-editable")


def package() -> None:
    # Old builds would otherwise be checked, installed, and uploaded with the new one.
    for old in DIST.glob("anet_vas_smb_mcp-*"):
        old.unlink()
    if not python("Build wheel and sdist", "-m", "build"):
        return
    wheels = sorted(DIST.glob("*.whl"))
    files = [str(p) for p in [*wheels, *sorted(DIST.glob("*.tar.gz"))]]
    python("Twine check", "-m", "twine", "check", *files)
    python("Wheel contents", "scripts/check_dist.py", "dist")

    # Run outside the repo so the installed wheel is tested, not src/.
    with tempfile.TemporaryDirectory(prefix="anet-wheel-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        clean = work / "venv"
        venv.create(clean, with_pip=True)
        bin_dir = clean / BIN
        exe = str(bin_dir / f"python{EXE}")
        env = {k: v for k, v in os.environ.items() if k.upper() not in {"PYTHONPATH", "PYTHONHOME", "PATH"}}
        env["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        if not run("Install wheel in a clean venv", [exe, "-m", "pip", "install", "-q", *map(str, wheels)], work, env):
            return
        shutil.copytree(ROOT / "tests", work / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        run("Installed command starts", [str(bin_dir / f"anet-vas-smb-mcp{EXE}"), "--help"], work, env)
        run(
            "Installed wheel carries the skill",
            [
                exe,
                "-c",
                "from anet_vas_smb_mcp.utils.skill_files import read_skill_text; "
                "assert 'anet-to-vas-smb-move' in read_skill_text()",
            ],
            work,
            env,
        )
        run("Stdio chain on the wheel", [exe, "-m", "unittest", "tests.test_stdio_chain", "-v"], work, env)
        run(
            "Eval on the wheel",
            [exe, "-m", "tests.eval.run", "--stdio", "--report", "eval-stdio.json", "--baseline", "tests/eval/baseline.json"],
            work,
            env,
        )


GROUPS = {"setup": [setup], "test": [test], "lint": [lint], "package": [package], "all": [test, lint, package]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("group", nargs="?", default="all", choices=list(GROUPS))
    args = parser.parse_args(argv)
    for group in GROUPS[args.group]:
        group()
    print("\n=== Summary")
    for name, ok, seconds in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name} ({seconds:.0f}s)")
    failed = sum(not ok for _, ok, _ in results)
    print(f"{failed} of {len(results)} steps failed." if failed else f"All {len(results)} steps passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
