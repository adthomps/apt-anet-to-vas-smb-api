"""Load the router skill and destination references from the checkout."""

from __future__ import annotations

from pathlib import Path

SKILL_NAME = "anet-to-vas-migration"
ROUTER_RELATIVE = "SKILL.md"
REFERENCE_FILES = (
    "references/hosted-checkout.md",
    "references/direct-api.md",
    "references/webhooks.md",
    "references/companions.md",
    "references/pointer-products.md",
)
SKILL_RESOURCE_URIS = {
    "skill://anet-to-vas-migration": ROUTER_RELATIVE,
    "skill://anet-to-vas-migration/references/hosted-checkout": REFERENCE_FILES[0],
    "skill://anet-to-vas-migration/references/direct-api": REFERENCE_FILES[1],
    "skill://anet-to-vas-migration/references/webhooks": REFERENCE_FILES[2],
    "skill://anet-to-vas-migration/references/companions": REFERENCE_FILES[3],
    "skill://anet-to-vas-migration/references/pointer-products": REFERENCE_FILES[4],
}


def skill_dir() -> Path:
    """Return skills/anet-to-vas-migration from this checkout.

    Skill-file packaging waits. The loader reads the folder beside the
    source tree or the current working directory.
    """
    starts = [Path(__file__).resolve(), Path.cwd().resolve()]
    seen: set[Path] = set()
    for start in starts:
        for parent in (start, *start.parents):
            if parent in seen:
                continue
            seen.add(parent)
            candidate = parent / "skills" / SKILL_NAME
            if (candidate / ROUTER_RELATIVE).is_file():
                return candidate
    raise FileNotFoundError(
        "Loadable skill folder skills/anet-to-vas-migration was not found. "
        "Skill packaging waits with packaging."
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
