"""Resolve which folder or repository to scan when the prompt did not say.

Order, and the server never guesses:
1. An explicit source argument.
2. The client's workspace roots (MCP roots/list). One root is confirmed with
   the user; several are listed and the user picks one.
3. MCP elicitation: a short form asking for a local path or a GitHub URL.
4. A needs_target reply with the exact question for the assistant to ask the
   user. No scan runs until a target is confirmed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import unquote, urlparse

from pydantic import BaseModel, Field, create_model

TARGET_QUESTION = (
    "Which code should I scan for the Authorize.Net integration? "
    "Give a local folder path (for example C:\\Users\\you\\shop or ~/shop) "
    "or a public GitHub URL or owner/repo (for example https://github.com/acme/shop, "
    "optionally with /tree/<branch>/<subfolder>)."
)

RootsProvider = Callable[[], Awaitable[list[str]]]
Elicitor = Callable[[str, list[str]], Awaitable[Optional[str]]]


class TargetForm(BaseModel):
    """Form shown to the user through MCP elicitation."""

    source: str = Field(
        description=(
            "Local folder path, or GitHub URL / owner/repo, to scan for Authorize.Net code. "
            "Include a subfolder or /tree/<branch>/<path> to narrow the scan."
        )
    )


class WriteConfirmForm(BaseModel):
    """Form shown before apply_file_writes writes the merchant tree."""

    confirm: str = Field(
        description="Type yes to write the listed files under the listed root. Silence is not opt-in."
    )


def _form_for(candidates: list[str]) -> type[BaseModel]:
    if len(candidates) != 1:
        return TargetForm
    return create_model(
        "TargetForm",
        source=(
            str,
            Field(
                default=candidates[0],
                description=TargetForm.model_fields["source"].description,
            ),
        ),
    )


@dataclass
class TargetResolution:
    source: str = ""
    how: str = ""
    question: str = ""
    candidates: list[str] = field(default_factory=list)

    @property
    def resolved(self) -> bool:
        return bool(self.source)


def normalize_source(raw: str) -> str:
    """Accept owner/repo shorthand and file:// URIs."""
    text = (raw or "").strip().strip('"').strip("'")
    if not text:
        return ""
    if text.startswith("file://"):
        parsed = urlparse(text)
        path = unquote(parsed.path)
        if len(path) > 2 and path[0] == "/" and path[2] == ":":
            path = path[1:]
        return path
    lowered = text.lower()
    if lowered.startswith(("http://", "https://")):
        return text
    if lowered.startswith("github.com/"):
        return "https://" + text
    parts = text.split("/")
    looks_like_path = (
        text.startswith(("/", "~", ".", "\\"))
        or (len(text) > 1 and text[1] == ":")
        or "\\" in text
    )
    if not looks_like_path and len(parts) == 2 and all(parts) and " " not in text:
        from anet_vas_smb_mcp.utils.runtime_flags import read_only_http

        local = Path(text)
        if not read_only_http and local.exists():
            return text
        return f"https://github.com/{parts[0]}/{parts[1]}"
    return text


def roots_to_paths(roots: list[Any]) -> list[str]:
    paths: list[str] = []
    for root in roots or []:
        uri = str(getattr(root, "uri", root) or "")
        path = normalize_source(uri)
        if path and path not in paths:
            paths.append(path)
    return paths


async def resolve_target(
    source: str = "",
    roots_provider: Optional[RootsProvider] = None,
    elicitor: Optional[Elicitor] = None,
) -> TargetResolution:
    explicit = normalize_source(source)
    if explicit:
        return TargetResolution(source=explicit, how="argument")

    candidates: list[str] = []
    if roots_provider is not None:
        try:
            candidates = await roots_provider()
        except Exception:  # noqa: BLE001 - a client without roots is normal
            candidates = []

    if elicitor is not None:
        if len(candidates) == 1:
            message = (
                f"No folder or repository was named. Scan the open workspace `{candidates[0]}` "
                "for Authorize.Net code? Keep that path to confirm, or replace it with another "
                "folder path or GitHub URL."
            )
        elif candidates:
            message = (
                "No folder or repository was named. Workspace folders: "
                + ", ".join(f"`{item}`" for item in candidates)
                + ". Enter the one to scan, or another folder path or GitHub URL."
            )
        else:
            message = TARGET_QUESTION
        try:
            answer = await elicitor(message, candidates)
        except Exception:  # noqa: BLE001 - client may not support elicitation
            answer = None
        answer = normalize_source(answer or "")
        if answer:
            return TargetResolution(source=answer, how="elicitation", candidates=candidates)

    if len(candidates) == 1:
        question = (
            f"Should I scan the open workspace folder `{candidates[0]}` for the Authorize.Net "
            "integration, or a different folder or GitHub repository?"
        )
    elif candidates:
        question = (
            "Which of these workspace folders should I scan for the Authorize.Net integration: "
            + ", ".join(f"`{item}`" for item in candidates)
            + "? Or name a different folder or GitHub repository."
        )
    else:
        question = TARGET_QUESTION
    return TargetResolution(how="needs_target", question=question, candidates=candidates)


def needs_target_reply(resolution: TargetResolution, tool: str) -> str:
    lines = [
        "# needs_target",
        "",
        "No folder or repository was named, so nothing was scanned. Do not guess a target.",
        "",
        "Ask the user this, then call "
        f"`{tool}` again with `source` set to their answer:",
        "",
        f"> {resolution.question}",
    ]
    if resolution.candidates:
        lines.extend(["", "Workspace folders the client shared:"])
        lines.extend(f"- `{item}`" for item in resolution.candidates)
    return "\n".join(lines)


def target_line(resolution: TargetResolution) -> str:
    how = {
        "argument": "named in the request",
        "elicitation": "confirmed by the user",
    }.get(resolution.how, resolution.how)
    return f"- Scan target: `{resolution.source}` ({how})"


def context_providers(ctx: Any) -> tuple[Optional[RootsProvider], Optional[Elicitor]]:
    """Build roots and elicitation callables from a FastMCP Context, when the client supports them."""
    if ctx is None:
        return None, None
    try:
        from mcp import types

        session = ctx.session
        has_roots = session.check_client_capability(types.ClientCapabilities(roots=types.RootsCapability()))
        has_elicit = session.check_client_capability(
            types.ClientCapabilities(elicitation=types.ElicitationCapability())
        )
    except Exception:  # noqa: BLE001
        return None, None

    roots_provider: Optional[RootsProvider] = None
    elicitor: Optional[Elicitor] = None
    if has_roots:

        async def _roots() -> list[str]:
            result = await session.list_roots()
            return roots_to_paths(list(result.roots or []))

        roots_provider = _roots
    if has_elicit:

        async def _elicit(message: str, candidates: list[str]) -> Optional[str]:
            result = await ctx.elicit(message=message, schema=_form_for(candidates))
            if getattr(result, "action", "") != "accept" or result.data is None:
                return None
            chosen = (getattr(result.data, "source", "") or "").strip()
            return chosen

        elicitor = _elicit
    return roots_provider, elicitor


def write_confirm_message(root: str, files: list[str]) -> str:
    listed = ", ".join(f"`{path}`" for path in files) or "(none)"
    return (
        f"Write these files under root `{root}`? {listed}. "
        "Type yes to write. Silence is not opt-in. Nothing is written until you confirm."
    )


async def elicit_write_confirm(ctx: Any, root: str, files: list[str]) -> str:
    """Ask the user to confirm the write.

    Returns ``confirmed``, ``declined``, or ``unsupported``.
    """
    if ctx is None:
        return "unsupported"
    try:
        from mcp import types

        session = ctx.session
        has_elicit = session.check_client_capability(
            types.ClientCapabilities(elicitation=types.ElicitationCapability())
        )
    except Exception:  # noqa: BLE001
        return "unsupported"
    if not has_elicit:
        return "unsupported"
    try:
        result = await ctx.elicit(message=write_confirm_message(root, files), schema=WriteConfirmForm)
    except Exception:  # noqa: BLE001
        return "unsupported"
    if getattr(result, "action", "") != "accept" or result.data is None:
        return "declined"
    chosen = str(getattr(result.data, "confirm", "") or "").strip().lower()
    return "confirmed" if chosen in {"yes", "y", "true"} else "declined"


def path_within_any_root(path: Path | str, roots: list[str]) -> bool:
    """True when ``path`` resolves inside one of ``roots``."""
    try:
        resolved = Path(path).expanduser().resolve()
    except (OSError, RuntimeError):
        return False
    for raw in roots:
        if not str(raw or "").strip():
            continue
        try:
            root = Path(raw).expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if resolved == root:
            return True
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False
