"""Supervised migration surfaces: gather, propose writes, compile/test commands.

These tools stay human-gated. They do not send a payment, do not invent merchant
values, and do not invent CIM/ARB migration steps. Default write mode is dry-run.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from anet_vas_smb_mcp.domain.manifest_audit import (
    audit_manifests,
    render_manifest_audit,
)
from anet_vas_smb_mcp.domain.scan_limits import (
    MAX_FILE_BYTES as MAX_FILE_BYTES,
)
from anet_vas_smb_mcp.domain.scan_limits import MAX_GATHER_FILES
from anet_vas_smb_mcp.domain.scan_limits import (
    MAX_GITHUB_FAILED_FETCHES as MAX_GITHUB_FAILED_FETCHES,
)
from anet_vas_smb_mcp.domain.scan_limits import (
    MAX_SCAN_FILE_BYTES as MAX_SCAN_FILE_BYTES,
)
from anet_vas_smb_mcp.domain.scan_limits import SKIP_DIR_NAMES as SKIP_DIR_NAMES
from anet_vas_smb_mcp.domain.write_policy import (
    ProposalValidation,
    _normalize_write_path,
    _parse_proposals,
    _path_has_symlink,
    _proposal_refusal,
    _target_in_root,
    _unified_diff,
    _write_path_reason,
)
from anet_vas_smb_mcp.domain.write_policy import (
    preview_write_status as preview_write_status,
)
from anet_vas_smb_mcp.services.github_scanner import (
    _OPENER as _OPENER,
)
from anet_vas_smb_mcp.services.github_scanner import ProgressFn, _gather_github
from anet_vas_smb_mcp.services.github_scanner import (
    _AllowlistRedirectHandler as _AllowlistRedirectHandler,
)
from anet_vas_smb_mcp.services.github_scanner import (
    _github_auth_header as _github_auth_header,
)
from anet_vas_smb_mcp.services.github_scanner import (
    _github_tree as _github_tree,
)
from anet_vas_smb_mcp.services.github_scanner import (
    _http_get_text as _http_get_text,
)
from anet_vas_smb_mcp.services.github_scanner import (
    _parse_github_url as _parse_github_url,
)
from anet_vas_smb_mcp.services.jwt_auth import (
    jwt_form_unanswered_reply,
    normalize_jwt_form,
    official_sdk_resources,
)
from anet_vas_smb_mcp.services.local_scanner import (
    _bound_local_source,
    _gather_local,
    _looks_like_url,
)
from anet_vas_smb_mcp.services.local_scanner import (
    _read_local_file as _read_local_file,
)
from anet_vas_smb_mcp.services.session_store import remember_scan
from anet_vas_smb_mcp.tools.inventory_tools import (
    YES_ANSWERS,
    InventoryToolHandler,
    _collect_facts,
    _detect_companions,
    _detect_product,
    _open_questions,
    _parse_answers,
    _parse_files,
    http_signature_refusal,
    is_http_signature,
    is_secret_path_name,
    language_unanswered_reply,
    resolve_coding_language,
)
from anet_vas_smb_mcp.utils.constants import ApiHosts, PortalUrls
from anet_vas_smb_mcp.utils.questionnaire import (
    claim_conflict,
    claim_conflict_reply,
    questionnaire_complete,
    walk_product,
)
from anet_vas_smb_mcp.utils.ready_answers import normalize_origin
from anet_vas_smb_mcp.utils.redact import mask_text
from anet_vas_smb_mcp.utils.skill_gates import start_refusal
from anet_vas_smb_mcp.utils.structured import (
    maybe_append,
    remember_structured,
    take_structured,
)
from anet_vas_smb_mcp.utils.target import path_within_any_root
from anet_vas_smb_mcp.utils.untrusted import (
    UNTRUSTED_SCAN_BANNER,
    quote_untrusted,
    sanitize_untrusted,
)


def _yes(value: Any) -> bool:
    return str(value or "").strip().lower() in YES_ANSWERS


class SupervisedToolHandler:
    def __init__(self, inventory: InventoryToolHandler | None = None) -> None:
        self.inventory = inventory or InventoryToolHandler()
        self._last_scan_target = ""
        self._last_validation = ProposalValidation(status="parse_error")
        self._validation_lock = threading.RLock()

    @property
    def last_scan_target(self) -> str:
        return self._last_scan_target

    @last_scan_target.setter
    def last_scan_target(self, value: str) -> None:
        self._last_scan_target = str(value or "")

    @property
    def last_validation(self) -> ProposalValidation:
        return self._last_validation

    @last_validation.setter
    def last_validation(self, value: ProposalValidation) -> None:
        self._last_validation = value

    def gather_anet_excerpts(
        self,
        source: str,
        hint: str = "",
        max_files: int = MAX_GATHER_FILES,
        workspace_roots: list[str] | None = None,
        on_progress: ProgressFn | None = None,
    ) -> str:
        refusal = start_refusal()
        if refusal:
            return refusal
        raw = (source or "").strip()
        if not raw:
            return (
                "# Gather refused\n\n"
                "Pass a local path or a public GitHub URL. "
                "This tool builds excerpts and then calls `inventory_anet_integration`. "
                "It does not send a payment and does not assume merchant values."
            )
        limit = max(1, min(int(max_files or MAX_GATHER_FILES), MAX_GATHER_FILES))
        if _looks_like_url(raw):
            self.last_scan_target = ""
            items, meta = _gather_github(raw, limit, on_progress=on_progress)
        else:
            bound = _bound_local_source(raw, workspace_roots)
            if isinstance(bound, str):
                return bound
            items, meta = _gather_local(bound, limit, on_progress=on_progress)
            if not isinstance(items, str):
                self.last_scan_target = str(bound if bound.is_dir() else bound.parent)
        if isinstance(items, str):
            return items
        refused = [item for item in items if item.get("refused")]
        usable = [item for item in items if not item.get("refused")]
        lines = [
            "# Gathered excerpts",
            "",
            UNTRUSTED_SCAN_BANNER,
            "",
            "- Guidance only. This MCP does not send a payment.",
            "- Prefer the existing excerpt inventory path. Merchant values stay unanswered until the code shows them or the user answers.",
            "- Secret files are refused. Demo values are not answers.",
            f"- Source: {quote_untrusted(meta.get('source'))}",
            f"- Mode: {quote_untrusted(meta.get('mode'))}",
            f"- Usable files: {len(usable)}",
            f"- Refused secret paths: {len(refused)}",
        ]
        if hint.strip():
            lines.append(f"- Client hint: {quote_untrusted(hint)}")
        if meta.get("authenticated"):
            lines.append(f"- authenticated: {sanitize_untrusted(meta['authenticated'])}")
        if meta.get("ref"):
            lines.append(f"- Branch: {quote_untrusted(meta['ref'])}")
        if meta.get("note"):
            lines.append(f"- Note: {sanitize_untrusted(meta['note'])}")
        if refused:
            lines.append("- Refused: " + ", ".join(quote_untrusted(item.get("path")) for item in refused[:20]))
        audit_text = render_manifest_audit(audit_manifests(usable))
        if audit_text:
            lines.extend(["", audit_text.rstrip()])
        if not usable:
            lines.extend(
                [
                    "",
                    "## Open questions",
                    "",
                    "- No usable source excerpts were gathered. Pass source excerpts, or choose a path/URL that includes page, route, and payment fields.",
                ]
            )
            fields = _gather_fields(usable, refused)
            return maybe_append("\n".join(lines), "gather", fields)
        files_json = json.dumps(
            [{"path": item["path"], "excerpt": item["excerpt"]} for item in usable],
            ensure_ascii=True,
        )
        scan_id = remember_scan(
            files_json=files_json,
            facts={},
            target=str(meta.get("source") or raw),
            mode=str(meta.get("mode") or ""),
            refused=[str(item.get("path") or "") for item in refused],
        )
        lines.append(f"- scan_id: `{scan_id}`")
        inventory = self.inventory.inventory_anet_integration(
            files=files_json, hint=hint, record_scan=False, scan_id=scan_id
        )
        inventory_fields = take_structured() or {}
        lines.extend(["", "## Inventory from gathered excerpts", "", inventory])
        fields = _gather_fields(usable, refused)
        fields["scan_id"] = scan_id
        for key, value in inventory_fields.items():
            if key in {"anet_vas_structured", "kind"}:
                continue
            fields.setdefault(key, value)
        return maybe_append("\n".join(lines), "gather", fields)

    def collect_excerpts(
        self,
        source: str,
        max_files: int = MAX_GATHER_FILES,
        workspace_roots: list[str] | None = None,
        on_progress: ProgressFn | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Return (files JSON, meta) for a local path or GitHub URL, or (error text, meta)."""
        raw = (source or "").strip()
        limit = max(1, min(int(max_files or MAX_GATHER_FILES), MAX_GATHER_FILES))
        if _looks_like_url(raw):
            self.last_scan_target = ""
            items, meta = _gather_github(raw, limit, on_progress=on_progress)
        else:
            bound = _bound_local_source(raw, workspace_roots)
            if isinstance(bound, str):
                meta = {"source": sanitize_untrusted(raw), "mode": "local", "error": True}
                return bound, meta
            items, meta = _gather_local(bound, limit, on_progress=on_progress)
            if not isinstance(items, str):
                self.last_scan_target = str(bound if bound.is_dir() else bound.parent)
        if isinstance(items, str):
            meta["error"] = True
            return items, meta
        usable = [item for item in items if not item.get("refused")]
        meta["refused"] = [item.get("path") for item in items if item.get("refused")]
        if not usable:
            meta["error"] = True
            return "No usable source excerpts were gathered from that path or URL.", meta
        files_json = json.dumps(
            [{"path": item["path"], "excerpt": item["excerpt"]} for item in usable],
            ensure_ascii=True,
        )
        meta["scan_id"] = remember_scan(
            files_json=files_json,
            facts={},
            target=str(meta.get("source") or raw),
            mode=str(meta.get("mode") or ""),
            refused=[str(path) for path in (meta.get("refused") or [])],
        )
        return files_json, meta

    def propose_file_writes(
        self,
        proposals: str,
        answers: str = "",
        files: str = "",
        mode: str = "dry_run",
        root: str = "",
        workspace_roots: list[str] | None = None,
    ) -> str:
        with self._validation_lock:
            return self._propose_file_writes(
                proposals=proposals,
                answers=answers,
                files=files,
                mode=mode,
                root=root,
                workspace_roots=workspace_roots,
            )

    def _propose_file_writes(
        self,
        proposals: str,
        answers: str = "",
        files: str = "",
        mode: str = "dry_run",
        root: str = "",
        workspace_roots: list[str] | None = None,
    ) -> str:
        self.last_validation = ProposalValidation(status="refused")
        mode_key = (mode or "dry_run").strip().lower() or "dry_run"
        if mode_key in {"dry-run", "dryrun", "propose"}:
            mode_key = "dry_run"
        if mode_key in {"write", "opt_in", "opt-in", "apply"}:
            return (
                "# Propose writes refused\n\n"
                "`propose_file_writes` is read-only. Call `apply_file_writes` only after the developer opts in. "
                "This tool never auto-writes the merchant tree."
            )
        if mode_key != "dry_run":
            return (
                "# Propose writes refused\n\n"
                "Mode must be `dry_run`. "
                "This tool never auto-writes the merchant tree."
            )
        root_text = (root or "").strip()
        if root_text and workspace_roots is not None:
            try:
                candidate = Path(root_text).expanduser().resolve()
            except (OSError, RuntimeError):
                self.last_validation = ProposalValidation(status="refused")
                return "# Propose writes refused\n\n`root` could not be resolved."
            if not path_within_any_root(candidate, workspace_roots):
                self.last_validation = ProposalValidation(status="refused")
                return (
                    "# Propose writes refused\n\n"
                    "`root` must stay inside the client's workspace roots or the resolved scan target."
                )
        parsed = _parse_proposals(proposals)
        if isinstance(parsed, str):
            self.last_validation = ProposalValidation(status="parse_error", message=parsed)
            return parsed
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            self.last_validation = ProposalValidation(status="parse_error", message=answer_map)
            return answer_map

        facts: dict[str, Any] = {"code_product": "unidentified", "companions": []}
        product = "unidentified"
        origin = str(answer_map.get("origin") or answer_map.get("targetOrigins") or "")
        if origin:
            origin_status, _stored = normalize_origin(origin)
            if origin_status == "invalid":
                return (
                    "# Propose writes refused\n\n"
                    "The origin is not a usable https page origin. "
                    "A package-registry host is not a Unified Checkout origin."
                )
        raw_form = str(answer_map.get("jwt_form") or "").strip()
        if is_http_signature(raw_form):
            return http_signature_refusal()
        if raw_form and not normalize_jwt_form(raw_form):
            return jwt_form_unanswered_reply()
        if not files.strip() and not questionnaire_complete(answer_map):
            return (
                "# Propose writes refused\n\n"
                "Propose does not open from answers alone. Pass inventory excerpts, "
                "or complete the questionnaire so the claimed integration is named. "
                "Answers stay user claims, not code signals."
            )
        if files.strip():
            file_items = _parse_files(files)
            if isinstance(file_items, str):
                return file_items
            usable = [item for item in file_items if not item.get("refused")]
            if usable:
                facts = _collect_facts(usable)
                product, _evidence, _missing = _detect_product(facts, "")
                facts["companions"] = _detect_companions(facts, "")
                facts["code_product"] = product
                claimed_conflict = claim_conflict(product, answer_map)
                if claimed_conflict:
                    self.last_validation = ProposalValidation(status="conflict", message=claim_conflict_reply(product, claimed_conflict))
                    return self.last_validation.message
        else:
            answer_map = dict(answer_map)
            answer_map.setdefault("wants_assessment", "yes")
        product = walk_product(str(facts.get("code_product") or product), answer_map)
        questions = _open_questions(product, facts, answer_map)
        required_open = [item for item in questions if item.get("required")]
        if required_open:
            lines = [
                "# Propose writes refused",
                "",
                "Required answers are still open. Do not write or propose a filled merchant tree yet.",
                "Ask and wait. A sample, a usual option, and silence are not answers.",
                "",
                "## Open required questions",
                "",
            ]
            for item in required_open:
                lines.append(f"- `{item['id']}`: {item['question']}")
            return "\n".join(lines)

        refused: list[str] = []
        accepted: list[dict[str, str]] = []
        for item in parsed:
            path = item["path"]
            content = item["content"]
            reason = _proposal_refusal(path, content, answer_map, facts)
            if reason:
                refused.append(f"`{path}`: {reason}")
                continue
            accepted.append({"path": path, "content": content})

        lines = [
            "# Propose file writes",
            "",
            f"- Mode: `{mode_key}`",
            "- Default is dry-run. This tool never auto-writes the merchant tree.",
            "- Secret paths stay refused. CIM/ARB migration files are not invented.",
            "- Merchant values stay placeholders unless the inventory or the answers supplied them.",
            "- This MCP does not send a payment.",
            f"- Accepted proposals: {len(accepted)}",
            f"- Refused proposals: {len(refused)}",
            "",
        ]
        if refused:
            lines.extend(["## Refused", ""])
            for row in refused:
                lines.append(f"- {row}")
            lines.append("")
        if not accepted:
            lines.append("No accepted proposals.")
            self.last_validation = ProposalValidation(status="none_accepted", accepted=accepted, refused=refused)
            return "\n".join(lines)

        root_text = (root or "").strip()
        root_path: Path | None = None
        if root_text:
            candidate = Path(root_text).expanduser().resolve()
            if workspace_roots is not None and not path_within_any_root(candidate, workspace_roots):
                self.last_validation = ProposalValidation(status="refused")
                return (
                    "# Propose writes refused\n\n"
                    "`root` must stay inside the client's workspace roots or the resolved scan target."
                )
            if candidate.is_dir():
                root_path = candidate

        lines.extend(["## Dry-run proposals", ""])
        existing: dict[str, Path] = {}
        for item in accepted:
            lines.append(f"### `{item['path']}`")
            lines.append("")
            target = _target_in_root(root_path, item["path"]) if root_path else None
            if target is not None and target.is_file():
                existing[item["path"]] = target
                lines.append("Existing file. Unified diff against the current content:")
                lines.append("")
                lines.append("```diff")
                lines.append(_unified_diff(target, item["path"], item["content"]))
                lines.append("```")
            else:
                lines.append("```")
                lines.append(item["content"])
                lines.append("```")
            lines.append("")

        lines.append(
            "Nothing was written. Call `apply_file_writes` with `answers.write_confirm=yes` and `root` only when the developer opts in."
        )
        if existing:
            lines.append(
                "Existing files are only replaced when `answers.overwrite=yes` is also set: "
                + ", ".join(f"`{path}`" for path in existing)
                + "."
            )
        self.last_validation = ProposalValidation(status="ready", accepted=accepted, refused=refused)
        remember_structured(
            "propose",
            {
                "accepted": [item["path"] for item in accepted],
                "refused": refused,
                "mode": mode_key,
            },
        )
        return "\n".join(lines)

    def apply_file_writes(
        self,
        proposals: str,
        answers: str = "",
        files: str = "",
        root: str = "",
        workspace_roots: list[str] | None = None,
        confirmed: bool = False,
    ) -> str:
        """Write accepted proposals after opt-in. Never auto-writes the merchant tree."""
        with self._validation_lock:
            return self._apply_file_writes(
                proposals=proposals,
                answers=answers,
                files=files,
                root=root,
                workspace_roots=workspace_roots,
                confirmed=confirmed,
            )

    def _apply_file_writes(
        self,
        proposals: str,
        answers: str = "",
        files: str = "",
        root: str = "",
        workspace_roots: list[str] | None = None,
        confirmed: bool = False,
    ) -> str:
        preview = self.propose_file_writes(proposals=proposals, answers=answers, files=files, root=root)
        if self.last_validation.status != "ready":
            return preview.replace("# Propose writes refused", "# Apply writes refused", 1).replace(
                "# Identification conflict", "# Apply writes refused", 1
            )
        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        parsed = _parse_proposals(proposals)
        if isinstance(parsed, str):
            return parsed
        facts: dict[str, Any] = {"code_product": "unidentified", "companions": []}
        if files.strip():
            file_items = _parse_files(files)
            if isinstance(file_items, str):
                return file_items
            usable = [item for item in file_items if not item.get("refused")]
            if usable:
                facts = _collect_facts(usable)
        accepted: list[dict[str, str]] = []
        refused: list[str] = []
        for item in parsed:
            reason = _proposal_refusal(item["path"], item["content"], answer_map, facts)
            if reason:
                refused.append(f"{quote_untrusted(item['path'])}: {reason}")
                continue
            accepted.append(item)
        lines = [
            "# Apply file writes",
            "",
            "- Opt-in only. This tool never auto-writes the merchant tree.",
            "- Secret paths stay refused. CIM/ARB migration files are not invented.",
            "- This MCP does not send a payment.",
            f"- Accepted proposals: {len(accepted)}",
            f"- Refused proposals: {len(refused)}",
            "",
        ]
        if refused:
            lines.extend(["## Refused", ""])
            lines.extend(f"- {row}" for row in refused)
            lines.append("")
        if not accepted:
            lines.append("No accepted proposals. Nothing was written.")
            return "\n".join(lines)
        if not confirmed and not _yes(answer_map.get("write_confirm")):
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    "- Opt-in required. Confirm the listed files and root, and set `answers.write_confirm` to `yes`.",
                    "- Silence is not opt-in. Nothing was written.",
                ]
            )
            return "\n".join(lines)
        root_text = (root or "").strip()
        if not root_text:
            lines.extend(["## Apply blocked", "", "- `root` is required for apply. Nothing was written."])
            return "\n".join(lines)
        root_path = Path(root_text).expanduser().resolve()
        if not root_path.is_dir():
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    f"- Root {quote_untrusted(root_path)} must be an existing directory. Nothing was written.",
                ]
            )
            return "\n".join(lines)
        allowed = [item for item in (workspace_roots or []) if str(item).strip()]
        if self.last_scan_target:
            allowed.append(self.last_scan_target)
        if workspace_roots is not None and not path_within_any_root(root_path, allowed):
            lines.extend(
                [
                    "## Apply blocked",
                    "",
                    "- `root` must stay inside the client's workspace roots or the resolved scan target.",
                    "- Nothing was written.",
                ]
            )
            return "\n".join(lines)
        overwrite_ok = _yes(answer_map.get("overwrite"))
        written: list[str] = []
        apply_refused: list[str] = []
        for item in accepted:
            target = _target_in_root(root_path, item["path"])
            if target is None:
                apply_refused.append(f"{quote_untrusted(item['path'])}: path escapes root.")
                continue
            unresolved = root_path / _normalize_write_path(item["path"])
            if _path_has_symlink(root_path, unresolved):
                apply_refused.append(f"{quote_untrusted(item['path'])}: symlink write targets are refused.")
                continue
            rel = target.relative_to(root_path).as_posix()
            if is_secret_path_name(str(target)):
                apply_refused.append(f"{quote_untrusted(item['path'])}: secret path refused.")
                continue
            path_reason = _write_path_reason(rel)
            if path_reason:
                apply_refused.append(f"{quote_untrusted(item['path'])}: {path_reason}.")
                continue
            if target.exists() and not target.is_file():
                apply_refused.append(f"{quote_untrusted(item['path'])}: target exists and is not a regular file.")
                continue
            if target.is_file() and not overwrite_ok:
                apply_refused.append(
                    f"{quote_untrusted(item['path'])}: file exists; set `answers.overwrite=yes` after reviewing the diff."
                )
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["content"], encoding="utf-8")
            written.append(str(target))
        lines.extend(["## Apply result", ""])
        if written:
            lines.append("- Wrote:")
            for path in written:
                lines.append(f"  - {quote_untrusted(path)}")
        else:
            lines.append("- Wrote nothing.")
        if apply_refused:
            lines.append("- Apply refused:")
            for row in apply_refused:
                lines.append(f"  - {row}")
        lines.append(
            "- Reminder: existing CIM profiles and ARB subscriptions still need the official PCI-compliant data transfer. This guide does not invent those steps."
        )
        remember_structured(
            "apply",
            {"written": written, "refused": apply_refused},
        )
        return "\n".join(lines)

    def get_compile_test_commands(
        self,
        language: str = "",
        files: str = "",
        answers: str = "",
        product: str = "",
    ) -> str:
        lang, language_error = resolve_coding_language(language, files, answers)
        if language_error:
            return language_error
        if not lang:
            return language_unanswered_reply()

        answer_map = _parse_answers(answers)
        if isinstance(answer_map, str):
            return answer_map
        product_label = (product or str(answer_map.get("product") or "")).strip() or "replacement"
        env_label = str(answer_map.get("environment") or "").strip().lower()
        raw_form = str(answer_map.get("jwt_form") or "").strip()
        if is_http_signature(raw_form):
            return http_signature_refusal()
        form_key = normalize_jwt_form(raw_form)
        if raw_form and not form_key:
            return jwt_form_unanswered_reply()
        host = ApiHosts.VAS_CAS if env_label in {"", "sandbox", "cas", "test"} else ApiHosts.VAS_PRODUCTION
        if env_label not in {"", "sandbox", "cas", "test", "production", "live"}:
            host = "(ask which environment first)"

        lines = [
            "# Compile and test commands",
            "",
            "- Commands and expected outcomes only. This MCP does not run merchant compile or test.",
            "- Do not run against live keys from this MCP. This MCP does not send a payment.",
            "- No crypto or signing recipes are included here.",
            f"- Language: `{lang}`",
            f"- Product context: `{product_label}`",
            f"- VAS host for human Sandbox/Production checks: `{host}`",
            (
                f"- JWT form: `{form_key}`"
                if form_key
                else "- JWT form: unanswered. Ask before treating auth compile/test as settled."
            ),
            "",
            "## Host commands",
            "",
        ]
        lines.extend(_language_commands(lang))
        if form_key == "rest_sdk":
            lines.extend(
                [
                    "",
                    official_sdk_resources(lang),
                    "",
                    "- After installing the official REST Client SDK in the merchant tree, run that language's "
                    "usual compile/unit tests. This MCP does not download the SDK or POST a payment.",
                ]
            )
        lines.extend(
            [
                "",
                "## Expected outcomes",
                "",
                "- Compile/unit tests exit 0 with no secret values printed.",
                *_compile_expected_outcomes(product_label, files, answer_map),
                "- Payment decline status is `DECLINED` on the official response-code page.",
                "- Keep session failure, shopper cancel, `DECLINED`, `INVALID_REQUEST`, and held-for-review labels separate.",
                f"- Sandbox results are visible at `{PortalUrls.SANDBOX}`. Production portal is `{PortalUrls.PRODUCTION}`.",
                "- Call `get_response_code_guide` for outcome wording. Call `check_replacement` on excerpts after the host writes files.",
                "",
                "## Out of scope for this MCP",
                "",
                "- Running these commands",
                "- Downloading or vendoring official SDK binaries",
                "- POSTing a payment",
                "- Filling merchant secrets or demo cards into the replacement",
            ]
        )
        return "\n".join(lines)


def _gather_fields(usable: list[dict[str, Any]], refused: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "usable_files": len(usable),
        "secret_refusals": sorted(str(item.get("path")) for item in refused),
    }


def _compile_expected_outcomes(
    product_label: str, files: str, answers: dict[str, Any]
) -> list[str]:
    product = (product_label or str(answers.get("product") or "")).strip()
    if files.strip():
        parsed = _parse_files(files)
        if not isinstance(parsed, str):
            usable = [item for item in parsed if not item.get("refused")]
            if usable:
                facts = _collect_facts(usable)
                detected, _evidence, _missing = _detect_product(facts, "")
                if detected and detected != "unidentified":
                    product = detected
    key = product.lower()
    if key in {"aim", "anet api", "anet_api"}:
        return [
            "- Payments REST: sale posts to `POST /pts/v2/payments`; approval and decline stay separate.",
            "- AUTH_CAPTURE stays a sale. Follow-on capture, refund, and void use the VAS payment id.",
        ]
    if key in {"sim", "dpm", "accept hosted", "accept.js", "accept ui", "sim and dpm"}:
        return [
            "- Unified Checkout: session created; checkout mounts; approval and decline stay separate.",
        ]
    if key in {"simple checkout", "pay by link"}:
        return [
            "- Pay by Link stays a pointer. Live create stays on `@visaacceptance/mcp`.",
        ]
    if key in {"accept customer", "cim"}:
        return [
            "- TMS REST manage: stored customers and payment instruments. No payment action.",
        ]
    if key in {"arb", "subscriptions"}:
        return [
            "- Subscriptions REST: plan and subscription on `/rbs/v1`. No charge product from ARB-only code.",
        ]
    return [
        "- Hosted checkout proof belongs on Unified Checkout. Custom API proof belongs on Payments REST.",
    ]


def _language_commands(language: str) -> list[str]:
    key = language.strip().lower()
    if key in {"python", "py"}:
        return [
            "- `python -m compileall .`",
            "- `python -m unittest discover -s tests -v`",
            "- Optional project smoke only when the merchant already has one; do not POST a payment.",
        ]
    if key in {"javascript", "js", "typescript", "ts", "node", "nodejs"}:
        return [
            "- `npm run build` when the project defines a build script",
            "- `npm test` when the project defines tests",
            "- Optional `npm run lint` when present",
            "- Do not start a live charge script against Production keys.",
        ]
    if key in {"java"}:
        return [
            "- `mvn -q test` or `./gradlew test`",
            "- Compile-only: `mvn -q -DskipTests compile` or `./gradlew classes`",
        ]
    if key in {"csharp", "c#", "dotnet"}:
        return [
            "- `dotnet build`",
            "- `dotnet test`",
        ]
    if key in {"go", "golang"}:
        return [
            "- `go test ./...`",
            "- `go build ./...`",
        ]
    if key in {"php"}:
        return [
            "- `composer install` only when the project already uses Composer",
            "- `./vendor/bin/phpunit` when PHPUnit is present",
            "- `php -l` on changed PHP files",
        ]
    if key in {"ruby"}:
        return [
            "- `bundle exec rake test` or `bundle exec rspec` when present",
            "- `ruby -c` on changed Ruby files",
        ]
    return [
        f"- Use the standard compile and unit-test entry points for `{mask_text(language)}`.",
        "- Prefer local unit tests before any Sandbox browser check.",
    ]

