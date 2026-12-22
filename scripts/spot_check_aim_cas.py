#!/usr/bin/env python3
"""CAS-only AIM spot-check gate. Fails if placeholders remain. Never sends a live request."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from anet_vas_smb_mcp.utils.constants import ApiHosts

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "examples" / "aim-cas-spot-check"

CAS_HOST = ApiHosts.VAS_CAS
CAS_HOSTNAME = ApiHosts.VAS_CAS_HOSTNAME
PRODUCTION_MARKERS = (
    ApiHosts.VAS_PRODUCTION,
    "://" + ApiHosts.VAS_PRODUCTION_HOSTNAME,
)
LIVE_FLAGS = {"--send", "--live", "--post"}

SCAN_FILES = (
    "placeholders.json",
    "retired-aim-request.json",
    "request.payment.json",
    "headers.jwt.json",
    "response.success.json",
    "response.declined.json",
    "README.md",
)


def _load_placeholders(example_dir: Path) -> tuple[list[str], list[str]]:
    data = json.loads((example_dir / "placeholders.json").read_text(encoding="utf-8"))
    replace = [str(item) for item in data.get("must_replace") or data.get("adam_must_replace") or []]
    signing = [str(item) for item in data.get("local_signing_placeholders") or []]
    return replace, signing


def _iter_example_text(example_dir: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for name in SCAN_FILES:
        path = example_dir / name
        if path.is_file():
            rows.append((name, path.read_text(encoding="utf-8")))
    return rows


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(flag in argv for flag in LIVE_FLAGS):
        print("FAIL: live Sandbox send is disabled in this example.")
        print("This script never POSTs /pts/v2/payments.")
        print("A later live Sandbox request is out of this prototype.")
        print("No live request was sent.")
        return 2

    parser = argparse.ArgumentParser(
        description="Check the AIM Sandbox example for leftover placeholders. Does not send a request."
    )
    parser.add_argument(
        "--dir",
        default=str(DEFAULT_DIR),
        help="Example directory to scan (default: committed CAS example).",
    )
    args = parser.parse_args(argv)
    example_dir = Path(args.dir)
    if not example_dir.is_dir():
        print(f"FAIL: example directory not found: {example_dir}")
        print("No live request was sent.")
        return 1

    failures: list[str] = []
    texts = _iter_example_text(example_dir)
    if not texts:
        failures.append(f"no example files found in {example_dir}")

    joined = "\n".join(text for _, text in texts)
    if CAS_HOST not in joined:
        failures.append(f"Sandbox host {CAS_HOST} is missing")
    if CAS_HOSTNAME not in joined:
        failures.append(f"Sandbox hostname {CAS_HOSTNAME} is missing")
    for marker in PRODUCTION_MARKERS:
        if marker in joined:
            failures.append(f"production host marker present: {marker}")

    try:
        # Canonical token list stays in the committed example, even when --dir is a filled local copy.
        replace, signing = _load_placeholders(DEFAULT_DIR)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot read committed placeholders.json ({exc})")
        print("No live request was sent.")
        return 1

    remaining: list[str] = []
    for token in replace + signing:
        hits = [name for name, text in texts if token in text]
        if hits:
            remaining.append(f"{token} in {', '.join(hits)}")

    print("AIM Sandbox spot-check gate")
    print(f"- Directory: {example_dir}")
    print(f"- Required host: {CAS_HOST}")
    print("- Live POST: disabled")

    if remaining:
        print("FAIL: placeholders are still present. Replace them in a local copy before any later Sandbox call.")
        for item in remaining:
            print(f"  - {item}")
        failures.append("placeholders remain")

    if failures:
        for item in failures:
            if item != "placeholders remain":
                print(f"FAIL: {item}")
        print("No live request was sent.")
        return 1

    print("PASS: placeholders replaced and Sandbox host is the only API host in this copy.")
    print("No live request was sent. This prototype does not authorize a Sandbox POST.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
