"""Load the router skill and destination references.

The bundled copy wins. A checkout or the working directory is searched only
when this process is running from a source tree, or when
``ANET_VAS_SMB_DEV_SKILL`` is set. A skill file dropped into the working
directory is not served otherwise.
"""

from __future__ import annotations

import os
from pathlib import Path

from anet_vas_smb_mcp.utils.constants import EnvNames

SKILL_NAME = "anet-to-vas-smb-move"
ROUTER_RELATIVE = "SKILL.md"
REFERENCE_FILES = (
    "references/hosted-checkout.md",
    "references/direct-api.md",
    "references/webhooks.md",
    "references/companions.md",
    "references/pointer-products.md",
    "references/platform-plugins.md",
    "references/enhancements.md",
    "references/cutover.md",
    "references/support.md",
)
SKILL_RESOURCE_URIS = {
    "skill://anet-to-vas-smb-move": ROUTER_RELATIVE,
    "skill://anet-to-vas-smb-move/references/hosted-checkout": REFERENCE_FILES[0],
    "skill://anet-to-vas-smb-move/references/direct-api": REFERENCE_FILES[1],
    "skill://anet-to-vas-smb-move/references/webhooks": REFERENCE_FILES[2],
    "skill://anet-to-vas-smb-move/references/companions": REFERENCE_FILES[3],
    "skill://anet-to-vas-smb-move/references/pointer-products": REFERENCE_FILES[4],
    "skill://anet-to-vas-smb-move/references/platform-plugins": REFERENCE_FILES[5],
    "skill://anet-to-vas-smb-move/references/enhancements": REFERENCE_FILES[6],
    "skill://anet-to-vas-smb-move/references/cutover": REFERENCE_FILES[7],
    "skill://anet-to-vas-smb-move/references/support": REFERENCE_FILES[8],
}


def _bundled_skill_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "bundled_skills" / SKILL_NAME


def _dev_skill_search() -> bool:
    return os.environ.get(EnvNames.DEV_SKILL, "").strip().lower() in {"1", "true", "yes"}


def _source_tree_root() -> Path | None:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "src" / "anet_vas_smb_mcp").is_dir():
            return parent
    return None


def _search_skill(starts: list[Path]) -> Path | None:
    seen: set[Path] = set()
    for start in starts:
        for parent in (start, *start.parents):
            if parent in seen:
                continue
            seen.add(parent)
            for relative in (
                Path("skills") / SKILL_NAME,
                Path(".agents") / "skills" / SKILL_NAME,
                Path(".claude") / "skills" / SKILL_NAME,
                Path(".github") / "skills" / SKILL_NAME,
            ):
                candidate = parent / relative
                if (candidate / ROUTER_RELATIVE).is_file():
                    return candidate
    return None


def skill_dir() -> Path:
    """Return the skill folder. Prefer the bundled copy.

    Search the checkout, and the working directory, only when running from a
    source tree or when ``ANET_VAS_SMB_DEV_SKILL`` is set.
    """
    bundled = _bundled_skill_dir()
    bundled_ok = (bundled / ROUTER_RELATIVE).is_file()
    source_root = _source_tree_root()
    dev = _dev_skill_search()
    if bundled_ok and not dev:
        return bundled
    starts: list[Path] = []
    if source_root is not None:
        starts.append(source_root)
        starts.append(Path(__file__).resolve())
    if dev:
        starts.append(Path.cwd().resolve())
    found = _search_skill(starts)
    if found is not None:
        return found
    if bundled_ok:
        return bundled
    raise FileNotFoundError(
        "Skill folder skills/anet-to-vas-smb-move was not found in a checkout or in the installed package. "
        "Reinstall the package."
    )


def read_skill_text(relative: str = ROUTER_RELATIVE) -> str:
    """Return the exact text of one skill file."""
    path = skill_dir() / relative
    if not path.is_file():
        raise FileNotFoundError(f"Skill file `{relative}` was not found.")
    return path.read_text(encoding="utf-8")


def resource_text(uri: str) -> str:
    relative = SKILL_RESOURCE_URIS.get(uri)
    if relative is None:
        known = ", ".join(SKILL_RESOURCE_URIS)
        raise KeyError(f"Unknown skill resource `{uri}`. Available: {known}")
    return read_skill_text(relative)
