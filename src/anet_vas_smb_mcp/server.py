#!/usr/bin/env python3
"""ANET → VAS SMB MCP server (FastMCP / stdio).

Guidance/blueprint MCP: draft integration guides and code-change suggestions
for hosted + custom paths across Sandbox and Production. Auth guidance is JWT
only. Makes no authenticated VAS call. Not a live transaction executor.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import CallToolResult

from anet_vas_smb_mcp.domain.tool_args import (
    AudienceName,
    AuthModeName,
    BacklogFormat,
    EnvironmentGuideTopic,
    FlowName,
    JsonText,
    MoveStateConfirm,
    PathModeName,
    SampleIdName,
    StyleName,
    SymptomName,
    TemplateTypeName,
    TopicName,
    VasEnvironmentName,
    coerce_json_text,
)
from anet_vas_smb_mcp.prompts import guidance
from anet_vas_smb_mcp.prompts.guidance import WORKFLOW_PROMPT
from anet_vas_smb_mcp.services.move_state import load_move_state as load_move_state_file
from anet_vas_smb_mcp.services.move_state import save_move_state as save_move_state_file
from anet_vas_smb_mcp.services.move_state import validate_move_state_write
from anet_vas_smb_mcp.services.scan_bind import bind_failed, bind_files
from anet_vas_smb_mcp.tools.blueprint_tools import BlueprintToolHandler
from anet_vas_smb_mcp.tools.coverage_tools import CoverageToolHandler
from anet_vas_smb_mcp.tools.inventory_tools import InventoryToolHandler
from anet_vas_smb_mcp.tools.migration_tools import MigrationToolHandler
from anet_vas_smb_mcp.tools.move_tools import MoveToolHandler
from anet_vas_smb_mcp.tools.offline_tools import (
    inspect_jwt_structure as inspect_jwt_structure_reply,
)
from anet_vas_smb_mcp.tools.offline_tools import (
    inspect_uc_capture_context as inspect_uc_capture_context_reply,
)
from anet_vas_smb_mcp.tools.offline_tools import (
    map_anet_response_code as map_anet_response_code_reply,
)
from anet_vas_smb_mcp.tools.offline_tools import (
    validate_request_payload as validate_request_payload_reply,
)
from anet_vas_smb_mcp.tools.supervised_tools import SupervisedToolHandler
from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog
from anet_vas_smb_mcp.utils.constants import EnvNames, PathConstants
from anet_vas_smb_mcp.utils.path_utils import ensure_app_directories, get_logs_dir
from anet_vas_smb_mcp.utils.redact import echo_safe, mask_text
from anet_vas_smb_mcp.utils.runtime_flags import github_https_source, set_read_only_http
from anet_vas_smb_mcp.utils.skill_files import SKILL_RESOURCE_URIS, resource_text
from anet_vas_smb_mcp.utils.skill_gates import (
    GATHER_TO_CHECK_TOOLS,
    note_registered_tool,
    set_registry_loader,
    start_refusal,
)
from anet_vas_smb_mcp.utils.structured import (
    call_with_structured,
    restore_structured,
    take_structured,
)
from anet_vas_smb_mcp.utils.target import (
    context_providers,
    elicit_write_confirm,
    needs_target_reply,
    normalize_source,
    resolve_target,
    target_line,
    write_confirm_message,
)
from anet_vas_smb_mcp.utils.tool_result import STRUCTURED_TOOLS, maybe_structure
from anet_vas_smb_mcp.utils.triage import best_topic_id

logger = logging.getLogger(__name__)

BASE_DIR: Optional[Path] = None
LOGGING_ENABLED: bool = False

mcp = FastMCP("anet-vas-smb-mcp", instructions=WORKFLOW_PROMPT)
READ_ONLY_HTTP = False
migration_handler = MigrationToolHandler()
blueprint_handler = BlueprintToolHandler()
coverage_handler = CoverageToolHandler()
inventory_handler = InventoryToolHandler()
supervised_handler = SupervisedToolHandler(inventory_handler)
move_handler = MoveToolHandler()


def _files_arg(files: str = "", scan_id: str = "") -> str:
    return bind_files(coerce_json_text(files), scan_id)


def _http_read_only() -> bool:
    enabled = bool(READ_ONLY_HTTP)
    set_read_only_http(enabled)
    return enabled


def _http_source_allowed(source: str) -> bool:
    text = (source or "").strip()
    if not text:
        return False
    if github_https_source(text) or text.lower().startswith("github.com/"):
        return True
    normalized = normalize_source(text)
    return github_https_source(normalized)


async def _client_workspace_roots(ctx: Context | None) -> list[str] | None:
    roots, _elicitor = context_providers(ctx)
    if roots is None:
        return None
    try:
        return await roots()
    except Exception:  # noqa: BLE001
        return []


async def _report_progress(ctx: Context | None, progress: float, total: float | None, message: str) -> None:
    if ctx is None:
        return
    try:
        await ctx.report_progress(progress, total, message)
    except Exception:  # noqa: BLE001
        return


def _progress_bridge(ctx: Context | None):
    if ctx is None:
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None

    def on_progress(progress: float, total: float | None, message: str) -> None:
        try:
            fut = asyncio.run_coroutine_threadsafe(
                _report_progress(ctx, progress, total, message), loop
            )
            fut.result(timeout=2)
        except Exception:  # noqa: BLE001
            return

    return on_progress


# Tools that can change files on the developer's machine. Every other tool only reads.
WRITE_TOOLS = {"apply_file_writes", "save_move_state"}
# Tools that may read the network (public GitHub) or the local tree when gathering.
OPEN_WORLD_TOOLS = {"gather_anet_excerpts", "write_discovery_report"}


def _tool_annotations(name: str):
    try:
        from mcp.types import ToolAnnotations
    except ImportError:  # pragma: no cover - older mcp
        return None
    if name in WRITE_TOOLS:
        return ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
    return ToolAnnotations(readOnlyHint=True, openWorldHint=name in OPEN_WORLD_TOOLS)


MIGRATION_PATH_TOOLS = frozenset(
    name for name in GATHER_TO_CHECK_TOOLS if name != "get_guidance_identity"
)


def _load_registered_tools() -> list[str]:
    manager = getattr(mcp, "_tool_manager", None)
    tools = getattr(manager, "_tools", None) or {}
    return sorted(str(name) for name in tools)


set_registry_loader(_load_registered_tools)


_DOC_BOILERPLATE = (
    "This tool does not send a payment.",
    "This MCP does not send a payment.",
    "Does not send a payment.",
    "This tool does not send a payment",
)


def _compact_tool_doc(doc: str) -> str:
    """Keep a short tool description so list_tools stays inside the context budget."""
    text = inspect.cleandoc(doc or "")
    if not text:
        return text
    head = text.partition("\nArgs:\n")[0]
    summary = re.split(r"\n\s*\n", head, maxsplit=1)[0].strip()
    for phrase in _DOC_BOILERPLATE:
        summary = summary.replace(phrase, "").strip()
    summary = " ".join(summary.split())
    if len(summary) > 140:
        summary = summary[:137].rstrip() + "..."
    return summary or head.strip()


def _strip_schema_titles(schema: Any) -> None:
    """Drop redundant JSON Schema titles so list_tools stays inside the context budget."""
    if isinstance(schema, dict):
        schema.pop("title", None)
        for value in schema.values():
            _strip_schema_titles(value)
    elif isinstance(schema, list):
        for value in schema:
            _strip_schema_titles(value)


def _compact_registered_schemas() -> None:
    manager = getattr(mcp, "_tool_manager", None)
    tools = getattr(manager, "_tools", None) or {}
    for tool in tools.values():
        _strip_schema_titles(getattr(tool, "parameters", None))
        _strip_schema_titles(getattr(tool, "output_schema", None))


def _tool():
    """Register a tool whose output never echoes a secret from its arguments."""

    def decorator(fn):
        gated = fn
        if fn.__name__ in MIGRATION_PATH_TOOLS:
            if asyncio.iscoroutinefunction(fn):

                @functools.wraps(fn)
                async def gated(*args, **kwargs):
                    refusal = start_refusal()
                    if refusal:
                        return refusal
                    return await fn(*args, **kwargs)

            else:

                @functools.wraps(fn)
                def gated(*args, **kwargs):
                    refusal = start_refusal()
                    if refusal:
                        return refusal
                    return fn(*args, **kwargs)

        structured_name = fn.__name__
        if asyncio.iscoroutinefunction(gated):

            @functools.wraps(gated)
            async def structured(*args, **kwargs):
                result = await gated(*args, **kwargs)
                return maybe_structure(structured_name, result)

        else:

            @functools.wraps(gated)
            def structured(*args, **kwargs):
                result = gated(*args, **kwargs)
                return maybe_structure(structured_name, result)

        if structured_name in STRUCTURED_TOOLS:
            structured.__annotations__ = dict(getattr(structured, "__annotations__", {}))
            structured.__annotations__["return"] = CallToolResult

        safe = echo_safe(structured)
        safe.__doc__ = _compact_tool_doc(fn.__doc__ or "")
        note_registered_tool(fn.__name__)
        annotations = _tool_annotations(fn.__name__)
        if annotations is not None:
            try:
                mcp.tool(annotations=annotations)(safe)
                return safe
            except TypeError:  # pragma: no cover - mcp without annotations support
                pass
        mcp.tool()(safe)
        return safe

    return decorator


def _prompt():
    """Register a prompt whose text never echoes a secret from its arguments."""

    def decorator(fn):
        safe = echo_safe(fn)
        mcp.prompt()(safe)
        return safe

    return decorator


def _configure_logging(enabled: bool, base_dir: Optional[Path]) -> None:
    """Logging must not write to stdout (MCP stdio transport)."""
    root = logging.getLogger()
    root.handlers.clear()
    if not enabled:
        root.addHandler(logging.NullHandler())
        root.setLevel(logging.CRITICAL)
        return
    ensure_app_directories(base_dir)
    log_path = get_logs_dir(base_dir) / PathConstants.LOG_FILE_NAME
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logger.info("Logging enabled at %s", log_path)


@_tool()
def get_integration_overview() -> str:
    """Return an Authorize.Net → VAS SMB move overview: environments, styles, and workflow.

    Call get_guidance_identity first, then inventory_anet_integration. This overview does not replace that order.
    """
    return migration_handler.get_integration_overview()


@_tool()
def list_vas_smb_apis(detailed: bool = False) -> str:
    """List Visa Acceptance SMB API product surfaces from the curated catalog.

    Boarding is out of this guide and is not listed.

    Args:
        detailed: When True, include key_endpoints for each API product.
    """
    return migration_handler.list_vas_smb_apis(detailed=detailed)


@_tool()
def draft_integration_blueprint(
    style: StyleName = "custom",
    environment: VasEnvironmentName = "sandbox",
    auth_mode: AuthModeName = "jwt",
    focus: str = "payments",
    blueprint_id: str = "",
    path_mode: PathModeName = "modify_existing",
    answers: JsonText = "",
) -> str:
    """Draft a markdown blueprint/guide for modifying or building a VAS SMB integration.

    Call after inventory, the open questions, and draft_move_plan.
    Covers hosted or custom style, Sandbox or Production, JWT, and modify-existing
    vs build-new including Sandbox-then-Production cutover.

    Args:
        style: hosted | custom
        environment: sandbox | production | live
        auth_mode: jwt | p12 | shared_secret | rest_sdk
        focus: payments | cim | arb | invoicing | tms | etc.
        blueprint_id: Optional curated id from the catalog://blueprints resource
        path_mode: modify_existing | build_new
    """
    return blueprint_handler.draft_integration_blueprint(
        style=style,
        environment=environment,
        auth_mode=auth_mode,
        focus=focus,
        blueprint_id=blueprint_id,
        path_mode=path_mode,
        answers=coerce_json_text(answers),
    )


@_tool()
def suggest_code_changes(
    style: StyleName = "custom",
    auth_mode: AuthModeName = "jwt",
    focus: str = "payments",
    language: str = "",
    current_stack: str = "anet_xml",
    path_mode: PathModeName = "modify_existing",
    answers: JsonText = "",
    files: JsonText = "",
    scan_id: str = "",
) -> str:
    """Return concrete code-change suggestions for ANET → VAS SMB (what to change in the repo).

    Call after draft_move_plan. A SIM request returns the Unified Checkout change only.
    An omitted language asks. Inventory excerpts that show one language can supply it.

    Args:
        style: hosted | custom
        auth_mode: jwt | p12 | shared_secret | rest_sdk
        focus: Feature focus (payments, cim/tms, arb/subscriptions, …)
        language: Implementation language when found or answered. Omitted language asks.
        current_stack: Hint such as anet_xml, accept_js, cim, arb
        path_mode: modify_existing | build_new
        answers: JSON object of question ids to answers, including language when answered.
        files: Same JSON excerpts passed to inventory_anet_integration, when the language should come from the source.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return blueprint_handler.suggest_code_changes(
        style=style,
        auth_mode=auth_mode,
        focus=focus,
        language=language,
        current_stack=current_stack,
        path_mode=path_mode,
        answers=coerce_json_text(answers),
        files=bound,
    )


@_tool()
def get_environment_guide(environment: EnvironmentGuideTopic = "overview", topic: TopicName = "overview") -> str:
    """Explain ANET XML hosts and VAS Sandbox vs Production hosts, portals, keys, and cutover practices.

    Args:
        environment: overview | sandbox | production | live | anet_sandbox | anet_production | apitest
        topic: overview, or hosts for the Production and Sandbox host and portal inventory.
    """
    if str(topic or "").strip().lower() == "hosts" or str(environment or "").strip().lower() == "hosts":
        return migration_handler.get_host_inventory()
    return blueprint_handler.get_environment_guide(environment=environment)


@_tool()
def get_integration_style_guide(style: StyleName = "overview") -> str:
    """Explain hosted vs custom integration styles and which APIs each typically uses.

    Args:
        style: overview | hosted | custom
    """
    return blueprint_handler.get_integration_style_guide(style=style)


@_tool()
def get_guidance_identity() -> str:
    """Identify this guidance server before a scan continues.

    Returns the package version, the JWT-only auth paragraph, the required tools,
    the identity source stamp, and the official Authorize.Net, VAS, and VAS SMB hubs.
    Quote this reply. Refuse to start a migration when gather-to-check tools are missing
    or the auth paragraph is stale. Connect one current anet-vas-smb-mcp server before gather.
    """
    return inventory_handler.get_guidance_identity()


@_tool()
def inventory_anet_integration(files: JsonText = "", hint: str = "", answers: JsonText = "", scan_id: str = "") -> str:
    """Identify an Authorize.Net integration from source excerpts.

    Pass files as a JSON list of path and excerpt. Do not pass .dev.vars, .env, or .p12 paths.
    Prefer gather_anet_excerpts when the client has a local path or public GitHub URL; that tool
    still feeds this same excerpt inventory path.
    Returns the detected product, detected companions from code signals, evidence, checkout facts, and open questions.
    A folder name or a client hint is not enough to name a companion. Demo material stays outside the catalog.

    Args:
        files: JSON list of objects with path and excerpt.
        hint: Optional product name the client already suspects.
        answers: Optional JSON object of user claims. Answers are not code signals.
        scan_id: Session scan id from a previous gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return inventory_handler.inventory_anet_integration(
        files=bound, hint=hint, answers=coerce_json_text(answers)
    )


@_tool()
async def gather_anet_excerpts(source: str = "", hint: str = "", max_files: int = 40, ctx: Context | None = None) -> str:
    """Gather text excerpts from a local path or public GitHub URL, then inventory them.

    `source` is optional. When the request names no folder or repository, the server checks the
    client's workspace roots and asks the user (MCP elicitation) to confirm or name one. A client
    without those features gets a `needs_target` reply with the exact question to ask the user.
    No scan runs until a target is confirmed. The server never guesses a target.

    Secret paths stay refused. Private repos are not cloned with stored credentials.
    Ask-and-wait rules still apply. Merchant values are not assumed from samples.
    This tool does not send a payment.

    Args:
        source: Local folder path, public github.com / raw.githubusercontent.com URL, or owner/repo. Optional.
        hint: Optional product name the client already suspects.
        max_files: Cap on usable text files (max 40).
    """
    from anet_vas_smb_mcp.tools.ops_deliverables import local_scan_disabled_reply

    if _http_read_only() and source.strip() and not _http_source_allowed(source):
        return local_scan_disabled_reply("gather_anet_excerpts")
    roots, elicitor = context_providers(ctx)
    resolution = await resolve_target(source, roots, elicitor)
    if not resolution.resolved:
        return needs_target_reply(resolution, "gather_anet_excerpts")
    if _http_read_only() and not _http_source_allowed(resolution.source):
        return local_scan_disabled_reply("gather_anet_excerpts")
    workspace_roots = None
    if roots is not None:
        try:
            workspace_roots = await roots()
        except Exception:  # noqa: BLE001
            workspace_roots = []
    await _report_progress(ctx, 0, 1, "Starting gather")
    packed = await asyncio.to_thread(
        call_with_structured,
        supervised_handler.gather_anet_excerpts,
        resolution.source,
        hint,
        max_files,
        workspace_roots,
        _progress_bridge(ctx),
    )
    reply, structured = packed
    restore_structured(structured)
    await _report_progress(ctx, 1, 1, "Gather complete")
    return target_line(resolution) + "\n\n" + reply


@_tool()
async def write_discovery_report(
    files: JsonText = "",
    source: str = "",
    audience: AudienceName = "merchant_developer",
    hint: str = "",
    max_files: int = 40,
    scan_id: str = "",
    ctx: Context | None = None,
) -> str:
    """Write a discovery report for the move from Authorize.Net to VAS SMB, shaped for one audience.

    Pass `files` (excerpts) or `source` (local path or public GitHub URL). With neither, the
    server resolves the target the same way as `gather_anet_excerpts` and asks the user rather
    than guessing. The report covers the current integration, companions, platform plugin
    swaps, VAS SMB package fit, stored-card and refund notices, optional enhancements, and
    open questions, shaped for one audience. Developers get `ANET_DISCOVERY.md` content with
    file evidence. `merchant_owner` gets a plain-language summary (what changes, what your
    customers will see, to-do list, rough timeline). `sales_engineer` gets a scoping sheet
    (effort per workstream, phases, risk register, business questions, entitlement checks).

    Args:
        files: JSON list of path and excerpt. Optional when source is given.
        source: Local folder path, GitHub URL, or owner/repo. Optional.
        audience: merchant_developer, isv_developer, sales_engineer, merchant_owner, or support.
            Everyday names also work: developer, dev, ISV, sales engineer, sales, owner,
            merchant owner, support agent.
        hint: Optional product name the client already suspects, for example
            "Virtual Terminal" or "Invoicing" for a merchant with little or no code.
        max_files: Cap on usable text files when gathering (max 40).
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    target = ""
    files = _files_arg(files, scan_id)
    if bind_failed(files):
        return files
    if not str(files).strip():
        from anet_vas_smb_mcp.tools.ops_deliverables import local_scan_disabled_reply

        if _http_read_only() and source.strip() and not _http_source_allowed(source):
            return local_scan_disabled_reply("write_discovery_report")
        roots, elicitor = context_providers(ctx)
        resolution = await resolve_target(source, roots, elicitor)
        if not resolution.resolved:
            return needs_target_reply(resolution, "write_discovery_report")
        if _http_read_only() and not _http_source_allowed(resolution.source):
            return local_scan_disabled_reply("write_discovery_report")
        workspace_roots = None
        if roots is not None:
            try:
                workspace_roots = await roots()
            except Exception:  # noqa: BLE001
                workspace_roots = []
        await _report_progress(ctx, 0, 1, "Starting discovery scan")
        packed = await asyncio.to_thread(
            call_with_structured,
            supervised_handler.collect_excerpts,
            resolution.source,
            max_files,
            workspace_roots,
            _progress_bridge(ctx),
        )
        (files, meta), structured = packed
        restore_structured(structured)
        if meta.get("error"):
            return files
        target = resolution.source
        await _report_progress(ctx, 1, 1, "Discovery scan complete")
    return move_handler.write_discovery_report(
        files=coerce_json_text(files), audience=audience, hint=hint, target=target
    )


@_tool()
def suggest_enhancements(files: JsonText = "", product: str = "", companions: str = "", scan_id: str = "") -> str:
    """List optional VAS SMB enhancements the merchant does not use on Authorize.Net today.

    Each item names the VAS SMB capability, a rough effort (none, config, code), and what it
    improves. Enhancements stay optional and separate from the core move.

    Args:
        files: JSON list of path and excerpt. Optional when product is given.
        product: Current Authorize.Net integration, for example SIM, AIM, or Accept.js.
        companions: Comma-separated companions, for example CIM,ARB.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return move_handler.suggest_enhancements(files=bound, product=product, companions=companions)


@_tool()
def draft_move_plan(
    files: JsonText = "",
    environment: str = "",
    jwt_form: str = "",
    language: str = "",
    path_mode: PathModeName = "modify_existing",
    answers: JsonText = "",
    destination: str = "",
    scan_id: str = "",
) -> str:
    """Return the scoped move plan from inventory findings and user answers.

    Unanswered choices stay open. Sample values are not answers. Authentication is JWT only.

    Args:
        files: Same JSON excerpts passed to inventory_anet_integration.
        environment: sandbox or production, when answered or found.
        jwt_form: p12, shared_secret, or rest_sdk, when the user chose one.
        language: Implementation language, when found or answered.
        path_mode: modify_existing or build_new.
        answers: JSON object of question ids to answers.
        destination: Confirmed destination, when the user chose it.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return inventory_handler.draft_migration_plan(
        files=bound,
        environment=environment,
        jwt_form=jwt_form,
        language=language,
        path_mode=path_mode,
        answers=coerce_json_text(answers),
        destination=destination,
    )


@_tool()
async def propose_file_writes(
    proposals: JsonText,
    answers: JsonText = "",
    files: JsonText = "",
    mode: str = "dry_run",
    root: str = "",
    scan_id: str = "",
    ctx: Context | None = None,
) -> str:
    """Propose replacement file writes after required answers are present.

    Read-only dry-run. Never writes the merchant tree. Call `apply_file_writes` only after
    the developer opts in. Secret paths stay refused. Merchant values are not invented.
    CIM/ARB migration files are not invented. This tool does not send a payment.

    Args:
        proposals: JSON list of objects with path and content.
        answers: JSON object of answered inventory questions.
        files: Optional source excerpts used to judge required answers.
        mode: dry_run only. Apply is a separate tool.
        root: Optional existing directory used only to show diffs.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    from anet_vas_smb_mcp.tools.ops_deliverables import local_scan_disabled_reply

    if _http_read_only() and str(root or "").strip():
        return local_scan_disabled_reply("propose_file_writes")
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    workspace_roots = await _client_workspace_roots(ctx)
    if workspace_roots is not None and supervised_handler.last_scan_target:
        workspace_roots = list(workspace_roots) + [supervised_handler.last_scan_target]
    return supervised_handler.propose_file_writes(
        proposals=coerce_json_text(proposals),
        answers=coerce_json_text(answers),
        files=bound,
        mode=mode,
        root=root,
        workspace_roots=workspace_roots,
    )


@_tool()
async def apply_file_writes(
    proposals: JsonText,
    answers: JsonText = "",
    files: JsonText = "",
    root: str = "",
    scan_id: str = "",
    ctx: Context | None = None,
) -> str:
    """Write previously proposed replacement files after the developer opts in.

    Lists the files and the root, then asks the user to confirm (MCP elicitation).
    `root` must stay inside the client's workspace roots or the resolved scan target.
    Never auto-writes the merchant tree. This tool does not send a payment.

    Args:
        proposals: JSON list of objects with path and content.
        answers: JSON object of answered inventory questions, including write_confirm=yes.
        files: Optional source excerpts used to judge required answers.
        root: Existing destination directory inside the workspace or scan target.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    from anet_vas_smb_mcp.tools.ops_deliverables import local_scan_disabled_reply

    if _http_read_only():
        return local_scan_disabled_reply("apply_file_writes")
    files = _files_arg(files, scan_id)
    if bind_failed(files):
        return files
    proposals = coerce_json_text(proposals)
    answers = coerce_json_text(answers)
    workspace_roots = await _client_workspace_roots(ctx)
    if workspace_roots is not None and supervised_handler.last_scan_target:
        workspace_roots = list(workspace_roots) + [supervised_handler.last_scan_target]
    preview = supervised_handler.propose_file_writes(
        proposals=proposals,
        answers=answers,
        files=files,
        root=root,
        workspace_roots=workspace_roots,
    )
    validation = supervised_handler.last_validation
    if validation.status != "ready":
        take_structured()
        return (
            preview.replace("# Propose file writes", "# Apply file writes", 1)
            .replace("# Propose writes refused", "# Apply writes refused", 1)
            .replace("# Identification conflict", "# Apply writes refused", 1)
        )
    parsed_paths: list[str] = []
    try:
        import json as _json

        data = _json.loads(proposals)
        if isinstance(data, dict):
            data = data.get("proposals") or data.get("files") or data.get("items") or []
        if isinstance(data, list):
            parsed_paths = [str(item.get("path") or "") for item in data if isinstance(item, dict)]
    except Exception:  # noqa: BLE001
        return "Could not parse `proposals` as JSON."
    if not parsed_paths:
        return "Pass `proposals` as a non-empty JSON list of path and content."
    decision = await elicit_write_confirm(ctx, root, parsed_paths)
    if decision == "unsupported":
        take_structured()
        return (
            "# Apply writes refused\n\n"
            "This MCP client does not support interactive write-confirmation dialogs. "
            "Review the dry-run diffs from `propose_file_writes` and apply them in your editor. "
            "Nothing was written."
        )
    if decision != "confirmed":
        take_structured()
        return (
            "# Apply writes refused\n\n"
            + write_confirm_message(root, parsed_paths)
            + "\n\nNothing was written."
        )
    return supervised_handler.apply_file_writes(
        proposals=proposals,
        answers=answers,
        files=files,
        root=root,
        workspace_roots=workspace_roots,
        confirmed=True,
    )


@_tool()
def check_replacement(
    files: JsonText,
    answers: JsonText = "",
    product: str = "",
    source_files: JsonText = "",
    destination: str = "",
    scan_id: str = "",
) -> str:
    """Compare replacement excerpts with the inventory and the answers.

    Pass the inventoried product, or the same excerpts inventory_anet_integration used.
    Unified Checkout session checks run only when that destination is Unified Checkout.
    Payment follow-on checks run only when the destination uses the payment path.
    When source excerpts show CIM or ARB, answers.cim_arb_manual_move_ack must be yes before
    this check can pass. The reply names the official PCI-compliant data transfer and does not invent transfer steps.
    Authentication is JWT only. A sample, a usual option, or silence is not a merchant value.
    The words "no dual run" are not a flag. A remaining Authorize.Net payment path beside
    the VAS path is a flag. This tool does not rewrite the folder and does not send a payment.

    Args:
        files: JSON list of replacement path and excerpt.
        answers: JSON object of the answers the replacement was supposed to use.
        product: Inventoried product, when inventory already named it.
        source_files: Same JSON excerpts passed to inventory_anet_integration.
        destination: Confirmed destination, when the user chose it.
        scan_id: Session scan id from gather or inventory. Used when source_files is omitted.
    """
    source = _files_arg(source_files, scan_id)
    if bind_failed(source):
        return source
    return inventory_handler.check_replacement(
        files=coerce_json_text(files),
        answers=coerce_json_text(answers),
        product=product,
        source_files=source,
        destination=destination,
    )


@_tool()
def get_compile_test_commands(
    language: str = "",
    files: JsonText = "",
    answers: JsonText = "",
    product: str = "",
    scan_id: str = "",
) -> str:
    """Return language-aware compile and test commands with expected outcomes.

    Commands only. This MCP does not run merchant compile or test and does not send a payment.
    No crypto or signing recipes.

    Args:
        language: Implementation language, when found or answered.
        files: Optional inventory excerpts that show one language.
        answers: Optional JSON answers that include language or environment.
        product: Optional inventoried product label for context.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return supervised_handler.get_compile_test_commands(
        language=language,
        files=bound,
        answers=coerce_json_text(answers),
        product=product,
    )


@_tool()
def get_product_mapping_table() -> str:
    """Return the locked ANET → VAS product mappings with decision depth.

    Destinations stay locked. Hosted and card-on-page shapes lock to Unified Checkout. Flex only when Unified Checkout cannot do the job shown in the code. Each path also returns when Flex is the fallback,
    when Webhooks are required, retired ANET pieces, replacements, JWT notes,
    Sandbox vs Production, hosted vs custom hints,
    and what not to duplicate (@visaacceptance/mcp).
    """
    return migration_handler.get_product_mapping_table()


@_tool()
def map_anet_concept(anet_concept: str, files: JsonText = "", answers: JsonText = "", scan_id: str = "") -> str:
    """Map a legacy Authorize.Net concept to VAS, including pick rules and replacements.

    Call after inventory and the questionnaire when the product was unidentified.
    Then draft_move_plan, lookup tools, get_code_template, and the coding tools.

    Locked destinations: SIM/DPM/Accept Hosted → Unified Checkout; AIM/ANET API → custom REST;
    Relay Response → Unified Checkout and/or Webhooks; Silent Post → Webhooks;
    Invoicing → Invoicing; Simple Checkout → Pay by Link.
    Additional products follow the current integration.

    Args:
        anet_concept: Legacy ANET feature, API name, or keyword (e.g. SIM, Relay Response).
        files: Optional inventory excerpts. Flex stays locked when those excerpts show Unified Checkout cannot.
        answers: Optional JSON answers. Claims stay user claims, not code signals.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return migration_handler.map_anet_concept(
        anet_concept, files=bound, answers=coerce_json_text(answers)
    )


@_tool()
def get_auth_guidance(
    mode: AuthModeName = "overview",
    language: str = "",
    environment: str = "",
    answers: JsonText = "",
    sdk_signing_key: str = "",
) -> str:
    """Explain VAS SMB JWT authentication: P12, shared secret key pair, or REST Client SDK.

    Unanswered `jwt` or overview keeps the three-form overview and asks which form to use.
    Setup steps for one form appear only after that form is answered.
    REST Client SDK install and config help appear only after the form is `rest_sdk`.
    This guide uses JWT only. No secret values.

    Modes: overview | jwt | p12 | shared_secret | rest_sdk.

    Args:
        mode: Auth topic to explain. Default overview is JWT only and does not choose a form.
        language: Implementation language. Required before REST Client SDK language help.
        environment: sandbox or production, when known. Do not assume Sandbox.
        answers: JSON object of answers, including jwt_form, language, environment, sdk_signing_key.
        sdk_signing_key: p12 or shared_secret, when the REST Client SDK signing key was answered.
    """
    return migration_handler.get_auth_guidance(
        mode=mode,
        language=language,
        environment=environment,
        answers=coerce_json_text(answers),
        sdk_signing_key=sdk_signing_key,
    )


@_tool()
def get_move_checklist(
    path_mode: PathModeName = "modify_existing",
    audience: str = "developer",
    refund_window_days: str = "",
) -> str:
    """Return a practical Authorize.Net → VAS SMB move checklist (Sandbox then Production).

    Args:
        path_mode: modify_existing | build_new (developer checklist).
        audience: developer (default) for the technical checklist; merchant_owner or
            sales_engineer (also "owner", "sales") for a plain-language checklist with the
            card-data transfer and Authorize.Net refund-retention steps.
        refund_window_days: Days pre-cutover Authorize.Net payments stay refundable. Unanswered stays open.
    """
    return migration_handler.get_migration_checklist(
        path_mode=path_mode, audience=audience, refund_window_days=refund_window_days
    )


@_tool()
def get_code_template(
    template_type: TemplateTypeName = "basic_payment",
    language: str = "",
    files: JsonText = "",
    answers: JsonText = "",
    jwt_form: str = "",
    scan_id: str = "",
) -> str:
    """Return a placeholder code/template sketch (env names only — never invent secrets).

    Templates: basic_payment | jwt_auth | uc_session | uc_browser | flex_session | payment_token | partner_solution_id | environment_switch | webhook_verifier | anet_refund_only_guard | cim_to_tms | arb_to_subscriptions | mle_middleware | db_id_migration | sandbox_smoke_script.
    A SIM coding start uses uc_session, not basic_payment.
    An omitted language asks. Inventory excerpts that show one language can supply it.
    Placeholders are not merchant facts. jwt still means JWT only.
    jwt_auth asks which JWT form to use when jwt_form is omitted.

    Args:
        template_type: Which template to return.
        language: Implementation language when found or answered. Omitted language asks.
        files: Same JSON excerpts passed to inventory_anet_integration, when the language should come from the source.
        answers: JSON object of question ids to answers, including language when answered.
        jwt_form: p12, shared_secret, or rest_sdk, when answered. Omitted means ask.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return migration_handler.get_code_template(
        template_type=template_type,
        language=language,
        files=bound,
        answers=coerce_json_text(answers),
        jwt_form=jwt_form,
    )


@_tool()
def get_field_map(anet_concept: str, files: JsonText = "", answers: JsonText = "", scan_id: str = "") -> str:
    """Map ANET fields/concepts to VAS fields for a locked product path.

    Covers SIM/DPM, AIM and ANET API (XML or JSON), SOAP for ARB or CIM, Relay Response, Silent Post,
    Invoicing, Simple Checkout, CIM/customer profiles, ARB, Reporting, ACH/eCheck,
    wallets, PayPal, 3DS/Payer Auth, AVS, and CVV. Call after map_anet_concept.

    Args:
        anet_concept: Product or field concept (e.g. SIM, AIM, CIM, Silent Post).
        files: Optional inventory excerpts. Flex stays locked when those excerpts show Unified Checkout cannot.
        answers: Optional JSON answers. Claims stay user claims, not code signals.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return coverage_handler.get_field_map(
        anet_concept, files=bound, answers=coerce_json_text(answers)
    )


@_tool()
def get_integration_flow(
    flow: FlowName,
    environment: VasEnvironmentName = "sandbox",
    files: JsonText = "",
    answers: JsonText = "",
    scan_id: str = "",
) -> str:
    """Return a step flow for a locked destination on Sandbox or Production.

    Flows: uc_capture_complete | flex_token_payment | custom_rest_payment_refund_void |
    cim_to_tms | arb_to_rbs | webhook_subscribe_verify | pay_by_link_pointer |
    invoicing_pointer | reporting_transaction_search | echeck_debit.
    Pay by Link and Invoicing flows are pointers — do not duplicate @visaacceptance/mcp.

    Args:
        flow: Flow id or alias (uc, unified_checkout, checkout, flex, aim, refund, webhook,
            subscriptions, pay by link, invoicing). `refund` branches on where the payment was taken.
        environment: sandbox | production | live
        files: Optional inventory excerpts. Flex stays locked when those excerpts show Unified Checkout cannot.
        answers: Optional JSON answers. Claims stay user claims, not code signals.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return coverage_handler.get_integration_flow(
        flow=flow,
        environment=environment,
        files=bound,
        answers=coerce_json_text(answers),
    )


@_tool()
def get_catalog_endpoint(
    endpoint: str, answers: JsonText = "", files: JsonText = "", scan_id: str = ""
) -> str:
    """Return required and optional properties for a catalog path this MCP already names.

    Call after get_field_map and before the coding start. Resolves only paths and sample ids
    already listed in the catalog. Unknown paths are refused. Missing merchant values stay
    questions. Unified Checkout session requests keep allowedPaymentTypes,
    country, locale, amount, currency, and https origins. Omit clientVersion by default.

    Args:
        endpoint: Catalog path or sample id, such as POST /uc/v1/sessions, uc_session,
            payment_sale, POST /tms/v2/customers, or webhook_subscribe.
        answers: Optional JSON object of question ids to answers.
        files: Optional inventory excerpts. Values found there are from inventory.
        scan_id: Session scan id from gather or inventory. Used when files is omitted.
    """
    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    return coverage_handler.get_catalog_endpoint(
        endpoint=endpoint, answers=coerce_json_text(answers), files=bound
    )


@_tool()
def get_api_sample(sample_id: SampleIdName, environment: VasEnvironmentName = "sandbox") -> str:
    """Return a minimal request/response sample with placeholders only (no secrets).

    Samples: uc_session | flex_session | payment_sale | echeck_debit | payment_token |
    payment_capture | payment_refund | payment_void | tms_customer | tms_payment_instrument |
    rbs_plan | rbs_subscription | webhook_subscribe | jwt_headers | pay_by_link_pointer |
    invoice_pointer | tss_search.

    Args:
        sample_id: Sample id or alias.
        environment: sandbox | production | live
    """
    return coverage_handler.get_api_sample(sample_id=sample_id, environment=environment)


@_tool()
def troubleshoot_integration(
    symptom: SymptomName,
    environment: VasEnvironmentName = "sandbox",
    auth_mode: AuthModeName = "jwt",
) -> str:
    """Route a symptom (free text or topic id) to the best troubleshooting topic.

    Returns the best topic, up to three candidate topics, and official doc links. The user's
    text is never repeated. Topics cover wrong host, auth mismatch, 401s, webhook signature,
    capture-context expiry and targetOrigins, Flex vs UC mixups, session 400, refunds of
    Authorize.Net payments, recurring billing not charging, a request for a non-JWT auth mode,
    and Authorize.Net hosts still in use after cutover.

    Args:
        symptom: Free text or topic id (wrong_host, auth_mismatch, http_401, webhook_signature,
            capture_context_expiry, flex_uc_mixup, session_400, anet_refund_after_cutover,
            recurring_not_charging, jwt_auth_requested, anet_host_still_in_use, or overview).
        environment: sandbox | production | live
        auth_mode: jwt | p12 | shared_secret | rest_sdk
    """
    return coverage_handler.troubleshoot_integration(
        symptom=symptom, environment=environment, auth_mode=auth_mode
    )


@_tool()
async def read_move_state(
    root: str = "",
    ctx: Context | None = None,
) -> str:
    """Load the optional opt-in workspace move-state ledger.

    Reads `ANET_MOVE_STATE.json` only. Does not write. Secret-looking keys are
    masked. This tool does not send a payment.

    Args:
        root: Existing directory inside the workspace or the resolved scan target.
    """
    from anet_vas_smb_mcp.tools.ops_deliverables import local_scan_disabled_reply

    if _http_read_only():
        return local_scan_disabled_reply("read_move_state")
    scan_target = supervised_handler.last_scan_target
    workspace_roots = await _client_workspace_roots(ctx)
    return load_move_state_file(root=root, workspace_roots=workspace_roots, scan_target=scan_target)


@_tool()
async def save_move_state(
    root: str = "",
    answers: JsonText = "",
    code_answers: JsonText = "",
    enhancements: JsonText = "",
    workstreams: JsonText = "",
    confirm: MoveStateConfirm = "",
    ctx: Context | None = None,
) -> str:
    """Save the optional opt-in workspace move-state ledger after the developer opts in.

    Writes `ANET_MOVE_STATE.json` only after `confirm=yes` and, when the client
    supports it, MCP elicitation. Confirmed answers stay labeled code-derived or
    user claim. Secret-looking keys are not stored. This tool does not send a payment.

    Args:
        root: Existing directory inside the workspace or the resolved scan target.
        answers: JSON object of user-claim answers.
        code_answers: JSON object of answers the inventory already showed.
        enhancements: JSON object of enhancement choices.
        workstreams: JSON object of per-workstream completion status.
        confirm: Must be yes to write.
    """
    from anet_vas_smb_mcp.tools.ops_deliverables import local_scan_disabled_reply

    if _http_read_only():
        return local_scan_disabled_reply("save_move_state")
    scan_target = supervised_handler.last_scan_target
    workspace_roots = await _client_workspace_roots(ctx)
    answers_text = coerce_json_text(answers)
    code_answers_text = coerce_json_text(code_answers)
    enhancements_text = coerce_json_text(enhancements)
    workstreams_text = coerce_json_text(workstreams)
    refused = validate_move_state_write(
        root=root,
        answers=answers_text,
        code_answers=code_answers_text,
        enhancements=enhancements_text,
        workstreams=workstreams_text,
        workspace_roots=workspace_roots,
        scan_target=scan_target,
    )
    if refused:
        return refused
    decision = await elicit_write_confirm(ctx, root or ".", ["ANET_MOVE_STATE.json"])
    if decision == "declined":
        return (
            "# Move state refused\n\n"
            "The write was not confirmed. Nothing was written."
        )
    opted_in = confirm if decision == "unsupported" else "yes"
    return save_move_state_file(
        root=root,
        answers=answers_text,
        code_answers=code_answers_text,
        enhancements=enhancements_text,
        workstreams=workstreams_text,
        confirm=opted_in,
        workspace_roots=workspace_roots,
        scan_target=scan_target,
    )


@_tool()
def validate_request_payload(endpoint: str = "", payload: JsonText = "", answers: JsonText = "") -> str:
    """Validate a draft placeholder JSON payload against the bundled catalog.

    Checks required properties, unknown or retired paths, non-HTTPS targetOrigins,
    unnecessary clientVersion pins, MLE envelope shape, and hardcoded PANs or secrets.
    Offline only. Does not send a payment.

    Args:
        endpoint: Catalog path or id, such as POST /uc/v1/sessions.
        payload: Draft JSON object. Placeholders only.
        answers: Optional JSON answers. Not used as merchant facts.
    """
    return validate_request_payload_reply(
        endpoint=endpoint,
        payload=coerce_json_text(payload),
        answers=coerce_json_text(answers),
    )


@_tool()
def inspect_jwt_structure(
    header_json: JsonText = "",
    claims_json: JsonText = "",
    method: str = "",
    path: str = "",
    environment: VasEnvironmentName = "sandbox",
) -> str:
    """Lint unsigned JWT headers and claims for common 401 causes.

    Refuses a compact JWT, a signature, or a secret. Does not sign or send a request.

    Args:
        header_json: Decoded JWT header JSON.
        claims_json: Decoded JWT claims JSON.
        method: HTTP method the caller intends, such as GET or POST.
        path: Request resource path, such as /pts/v2/payments.
        environment: sandbox or production. Production is a host check only.
    """
    return inspect_jwt_structure_reply(
        header_json=coerce_json_text(header_json),
        claims_json=coerce_json_text(claims_json),
        method=method,
        path=path,
        environment=str(environment or "sandbox"),
    )


@_tool()
def inspect_uc_capture_context(claims_json: JsonText = "", expected_origin: str = "") -> str:
    """Inspect decoded Unified Checkout capture-context claims.

    Diagnoses session_400 and browser mount failures from exp, targetOrigins,
    allowedPaymentTypes, and clientLibraryIntegrity. Does not send a payment.

    Args:
        claims_json: Decoded non-secret capture-context claims.
        expected_origin: https page origin the browser will use, when known.
    """
    return inspect_uc_capture_context_reply(
        claims_json=coerce_json_text(claims_json),
        expected_origin=expected_origin,
    )


@_tool()
def map_anet_response_code(
    code: str = "",
    avs: str = "",
    cvv: str = "",
    echeck_code: str = "",
) -> str:
    """Map Authorize.Net response, AVS, CVV, and eCheck codes to VAS SMB fields.

    Does not send a payment and does not invent a 1:1 reasonCode crosswalk.

    Args:
        code: Authorize.Net responseCode 1, 2, 3, or 4.
        avs: Authorize.Net AVS letter.
        cvv: Authorize.Net CVV letter.
        echeck_code: eCheck return code such as R01.
    """
    return map_anet_response_code_reply(code=code, avs=avs, cvv=cvv, echeck_code=echeck_code)


@_tool()
def export_move_backlog(
    scan_id: str = "",
    files: JsonText = "",
    answers: JsonText = "",
    format: BacklogFormat = "markdown",
) -> str:
    """Export draft_move_plan workstreams as Jira, Linear, or GitHub Issues tickets.

    Formats: markdown, csv, json. Keep ARB until the PCI transfer and Subscriptions are live.
    Does not send a payment.

    Args:
        scan_id: Session scan id from gather or inventory.
        files: Source excerpts when scan_id is omitted.
        answers: JSON answers for the plan.
        format: markdown, csv, or json.
    """
    from anet_vas_smb_mcp.tools.ops_deliverables import (
        export_move_backlog as render_backlog,
    )
    from anet_vas_smb_mcp.utils.workstreams import detect_workstreams

    bound = _files_arg(files, scan_id)
    if bind_failed(bound):
        return bound
    plan = inventory_handler.draft_migration_plan(files=bound, answers=coerce_json_text(answers))
    plan_head = plan.lstrip()[:80].lower()
    if plan_head.startswith("# identification conflict") or plan_head.startswith("# mixed") or "refus" in plan_head:
        return plan
    parsed = _parse_files_for_backlog(bound)
    workstreams: list[str] = []
    if parsed:
        from anet_vas_smb_mcp.domain.detection import (
            _detect_companions,
            _detect_product,
        )
        from anet_vas_smb_mcp.domain.facts import _collect_facts
        from anet_vas_smb_mcp.domain.platforms import _mark_plugin_method
        from anet_vas_smb_mcp.utils.questionnaire import effective_product

        usable = [item for item in parsed if not item.get("refused")]
        facts = _collect_facts(usable) if usable else {}
        _mark_plugin_method(facts)
        product, _evidence, _missing = _detect_product(facts, "")
        facts["companions"] = _detect_companions(facts, "")
        facts["code_product"] = product
        answer_map = {}
        raw_answers = coerce_json_text(answers)
        if raw_answers.strip():
            try:
                loaded = json.loads(raw_answers)
                if isinstance(loaded, dict):
                    answer_map = loaded
            except json.JSONDecodeError:
                answer_map = {}
        walk, _source = effective_product(product, answer_map)
        rows = detect_workstreams(walk, facts, facts.get("companions") or [], answer_map)
        workstreams = [str(row.get("id") or "") for row in rows if row.get("id")]
    return render_backlog(plan, workstreams, format)


def _parse_files_for_backlog(files: str) -> list:
    from anet_vas_smb_mcp.domain.parsing import _parse_files

    parsed = _parse_files(files) if str(files or "").strip() else []
    return parsed if isinstance(parsed, list) else []


def inventory_handler_facts(parsed: list) -> dict:
    from anet_vas_smb_mcp.domain.facts import _collect_facts

    usable = [item for item in parsed if not item.get("refused")]
    return _collect_facts(usable) if usable else {}


@_tool()
def get_response_code_guide(status: str = "", reason: str = "") -> str:
    """Return Visa Acceptance response-code testing guidance from the official page.

    Payment decline status is DECLINED. Optional filters: status and reason.
    Points at official Sandbox test-data and response-code pages. Does not send a
    payment, does not paste card tables, and does not fill a test card into a replacement.

    Args:
        status: Optional payment status filter, such as DECLINED or AUTHORIZED.
        reason: Optional reason code filter.
    """
    return migration_handler.get_response_code_guide(status=status, reason=reason)


_compact_registered_schemas()


def _register_skill_resources() -> None:
    """Expose the router skill and destination references as MCP resources."""
    descriptions = {
        "skill://anet-to-vas-smb-move": (
            "Router skill for an Authorize.Net to VAS SMB move. "
            "Same text as skills/anet-to-vas-smb-move/SKILL.md."
        ),
        "skill://anet-to-vas-smb-move/references/hosted-checkout": (
            "Hosted-checkout procedure after inventory. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/direct-api": (
            "Direct API procedure after inventory. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/webhooks": (
            "Webhook procedure after inventory. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/companions": (
            "Companion procedure after inventory names a companion. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/pointer-products": (
            "Pay by Link and Invoicing pointer procedure. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/platform-plugins": (
            "Platform plugin swap procedure. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/enhancements": (
            "Optional VAS SMB enhancements procedure. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/cutover": (
            "Stored-card transfer, Authorize.Net refund path, and retirement notices. Same text as the matching skill reference."
        ),
        "skill://anet-to-vas-smb-move/references/support": (
            "Support triage: symptom routing, refunds of Authorize.Net payments, recurring billing, "
            "and JWT-only auth. Same text as the matching skill reference."
        ),
    }
    for uri in SKILL_RESOURCE_URIS:
        name = uri.rsplit("/", 1)[-1]

        def _reader(resource_uri: str):
            def _read() -> str:
                return resource_text(resource_uri)

            return _read

        mcp.resource(
            uri,
            name=name,
            description=descriptions[uri],
            mime_type="text/markdown",
        )(_reader(uri))


_register_skill_resources()


def _register_catalog_resources() -> None:
    """Expose static catalog tables as MCP resources."""

    def _blueprints() -> str:
        return blueprint_handler.list_blueprints()

    def _mapping() -> str:
        return migration_handler.get_product_mapping_table()

    def _apis() -> str:
        return migration_handler.list_vas_smb_apis(detailed=False)

    def _hosts() -> str:
        return migration_handler.get_host_inventory()

    mcp.resource(
        "catalog://blueprints",
        name="blueprints",
        description="Curated hosted and custom integration blueprints.",
        mime_type="application/json",
    )(_blueprints)
    mcp.resource(
        "catalog://product_mapping_table",
        name="product_mapping_table",
        description="Locked Authorize.Net to VAS SMB product mappings.",
        mime_type="text/markdown",
    )(_mapping)
    mcp.resource(
        "catalog://vas_smb_apis",
        name="vas_smb_apis",
        description="Visa Acceptance SMB API product surfaces from the curated catalog.",
        mime_type="text/markdown",
    )(_apis)
    mcp.resource(
        "catalog://host_inventory",
        name="host_inventory",
        description="Production and Sandbox API hosts, portals, and Authorize.Net form URLs.",
        mime_type="text/markdown",
    )(_hosts)


_register_catalog_resources()


@_prompt()
def anet_to_vas_workflow(focus: str = "", path_mode: str = "modify_existing") -> str:
    """Force the identity → inventory → questions → plan → coding-start workflow."""
    return (
        guidance.WORKFLOW_PROMPT
        + f"\n\nCurrent focus: `{mask_text(focus) or 'unidentified'}`. Path mode: `{mask_text(path_mode)}`.\n"
        "Start with get_guidance_identity, then inventory_anet_integration. "
        "Do not assume SIM while the product is unidentified."
    )


TRIAGE_FOLLOW_UPS = {
    "http_401": ("get_auth_guidance for JWT", "get_api_sample for jwt_headers"),
    "auth_mismatch": ("get_auth_guidance for JWT", "get_api_sample for jwt_headers"),
    "jwt_auth_requested": (
        "get_auth_guidance with the chosen JWT form (p12, shared_secret, or rest_sdk)",
    ),
    "wrong_host": ("get_environment_guide with topic hosts",),
    "anet_host_still_in_use": (
        "get_environment_guide with topic hosts",
        "write_discovery_report with audience support",
    ),
    "anet_refund_after_cutover": ("get_integration_flow with flow `refund`",),
    "recurring_not_charging": ("get_integration_flow with flow `arb_to_rbs`", "get_field_map for ARB"),
    "webhook_signature": ("get_integration_flow with flow `webhook_subscribe_verify`",),
    "capture_context_expiry": ("get_integration_flow with flow `uc_capture_complete`", "get_api_sample for uc_session"),
    "session_400": ("get_catalog_endpoint for POST /uc/v1/sessions", "get_api_sample for uc_session"),
    "flex_uc_mixup": ("map_anet_concept for the current product", "get_integration_flow for that product"),
}


@_prompt()
def assess_anet_repo(source: str = "") -> str:
    """Assess an Authorize.Net repository before drafting a replacement."""
    return (
        "Assess an Authorize.Net repository for a VAS SMB move.\n"
        "1. Call get_guidance_identity.\n"
        "2. Call gather_anet_excerpts or inventory_anet_integration. Keep scan_id.\n"
        "3. Call write_discovery_report.\n"
        f"Source hint: `{mask_text(source) or 'ask the user'}`. Do not guess a target. Do not send a payment."
    )


@_prompt()
def plan_mle_2027_readiness() -> str:
    """Plan Message-Level Encryption readiness ahead of March 1, 2027."""
    return (
        "Plan MLE readiness. Optional request and response MLE is required. "
        "GET and DELETE request MLE stays N/A. Not Enabled stays Not Enabled.\n"
        "1. Call get_guidance_identity.\n"
        "2. Inventory the current integration.\n"
        "3. Call get_catalog_endpoint for each locked path and read the MLE lines.\n"
        "4. Call get_code_template with mle_middleware after language and JWT form are answered.\n"
        "Do not paste a crypto recipe. Do not send a payment."
    )


@_prompt()
def audit_cutover_readiness(refund_window_days: str = "") -> str:
    """Audit cutover, Day-1 monitoring, and Authorize.Net decommission readiness."""
    window = mask_text(refund_window_days) or "unanswered"
    return (
        "Audit cutover readiness.\n"
        "1. Call get_guidance_identity.\n"
        "2. Call draft_move_plan with the answered questions.\n"
        f"3. Call get_move_checklist with refund_window_days=`{window}`.\n"
        "4. Confirm CIM/ARB acknowledgment when those companions are present.\n"
        "Do not invent a refund window. Do not send a payment."
    )


@_prompt()
def triage_post_cutover_issue(symptom: str = "") -> str:
    """Triage a symptom after cutover using support tools only."""
    return (
        "Triage a post-cutover issue.\n"
        "1. Call troubleshoot_integration with the symptom.\n"
        "2. Open skill reference support.\n"
        "3. Use get_integration_flow for refund when the payment was taken on Authorize.Net.\n"
        f"Symptom hint: `{mask_text(symptom) or 'ask the user'}`.\n"
        "Do not repeat secrets. Do not send a payment."
    )


@_prompt()
def troubleshoot_vas_smb(symptom: str = "http_401") -> str:
    """Route a symptom to the best troubleshooting topic, then the matching follow-up tools."""
    rows = load_guidance_catalog().get("troubleshooting") or []
    topic = best_topic_id(symptom, rows)
    lines = ["Diagnose a VAS SMB integration issue using MCP tools only."]
    if topic:
        lines.append(f"1. Call troubleshoot_integration with symptom=`{topic}`.")
        follow = TRIAGE_FOLLOW_UPS.get(topic, ("get_auth_guidance for JWT",))
    else:
        lines.append(
            "1. The symptom did not match a topic. Call troubleshoot_integration with symptom=`overview` "
            "and ask the user which topic fits."
        )
        follow = ("get_environment_guide with topic hosts if the host may be wrong",)
    for index, step in enumerate(follow, start=2):
        lines.append(f"{index}. Call {step}.")
    lines.append("Do not repeat secret values from the user's message. Do not invent secrets or execute live charges.")
    return "\n".join(lines)


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def start_server(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8000) -> None:
    global READ_ONLY_HTTP
    if LOGGING_ENABLED:
        ensure_app_directories(BASE_DIR)
    _configure_logging(LOGGING_ENABLED, BASE_DIR)
    if transport == "streamable-http":
        READ_ONLY_HTTP = True
        set_read_only_http(True)
        mcp.settings.host = host
        mcp.settings.port = port
        if host.strip().lower() not in _LOOPBACK_HOSTS:
            print(
                "Warning: streamable-http is bound to a non-loopback host. "
                "Front this server with reverse-proxy authentication before exposing it.",
                file=sys.stderr,
            )
        logger.info("Starting anet-vas-smb-mcp (streamable-http, read-only)")
        mcp.run(transport="streamable-http")
        return
    READ_ONLY_HTTP = False
    set_read_only_http(False)
    logger.info("Starting anet-vas-smb-mcp (stdio)")
    mcp.run()


def main(argv: list[str] | None = None) -> None:
    global BASE_DIR, LOGGING_ENABLED, READ_ONLY_HTTP
    args = list(sys.argv[1:] if argv is None else argv)
    transport = "stdio"
    host = "127.0.0.1"
    port = 8000

    if "--help" in args or "-h" in args:
        print(
            "anet-vas-smb-mcp — ANET → VAS SMB guidance/blueprint MCP\n\n"
            "Usage:\n"
            "  anet-vas-smb-mcp start [--data-dir PATH] [--enable-logging] [--transport stdio|streamable-http] [--host HOST] [--port PORT]\n"
            "  anet-vas-smb-mcp [--data-dir PATH] [--enable-logging] [--transport stdio|streamable-http] [--host HOST] [--port PORT]\n\n"
            "Env credentials (optional for guidance tools): see .env.example\n",
            file=sys.stderr,
        )
        return

    if args and args[0] == "start":
        args = args[1:]

    i = 0
    while i < len(args):
        if args[i] == "--data-dir" and i + 1 < len(args):
            BASE_DIR = Path(args[i + 1]).expanduser().resolve()
            i += 2
            continue
        if args[i] == "--enable-logging":
            LOGGING_ENABLED = True
            i += 1
            continue
        if args[i] == "--transport" and i + 1 < len(args):
            transport = args[i + 1].strip().lower()
            i += 2
            continue
        if args[i] == "--host" and i + 1 < len(args):
            host = args[i + 1].strip() or host
            i += 2
            continue
        if args[i] == "--port" and i + 1 < len(args):
            try:
                port = int(args[i + 1])
            except ValueError:
                print("Unknown port. Use an integer from 1 to 65535.", file=sys.stderr)
                sys.exit(2)
            if port < 1 or port > 65535:
                print("Unknown port. Use an integer from 1 to 65535.", file=sys.stderr)
                sys.exit(2)
            i += 2
            continue
        print(f"Unknown argument: {args[i]}", file=sys.stderr)
        sys.exit(2)

    if transport not in {"stdio", "streamable-http"}:
        print("Unknown transport. Use stdio or streamable-http.", file=sys.stderr)
        sys.exit(2)
    if transport == "streamable-http":
        READ_ONLY_HTTP = True
        set_read_only_http(True)
    else:
        set_read_only_http(False)

    if os.getenv(EnvNames.ENABLE_LOGGING, "").strip().lower() in {"1", "true", "yes"}:
        LOGGING_ENABLED = True

    start_server(transport, host=host, port=port)


if __name__ == "__main__":
    main()
