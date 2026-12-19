"""Load the router skill and destination references from the checkout."""

from __future__ import annotations

from pathlib import Path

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


def skill_dir() -> Path:
    """Return skills/anet-to-vas-smb-move.

    A checkout wins: the loader looks beside the source tree and the current
    working directory first. An installed package (pipx, uvx, pip) falls back
    to the copy bundled into the wheel at build time.
    """
    starts = [Path(__file__).resolve(), Path.cwd().resolve()]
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
    bundled = Path(__file__).resolve().parents[1] / "bundled_skills" / SKILL_NAME
    if (bundled / ROUTER_RELATIVE).is_file():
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
