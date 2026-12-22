"""One inventory walk per tool call: parse, facts, product, and destination."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from anet_vas_smb_mcp.domain.destination import FLEX_ID, destination_id
from anet_vas_smb_mcp.domain.detection import (
    _detect_companions,
    _detect_product,
    mixed_tree_products,
    mixed_tree_reply,
)
from anet_vas_smb_mcp.domain.facts import _collect_facts
from anet_vas_smb_mcp.domain.parsing import _parse_answers, _parse_files
from anet_vas_smb_mcp.domain.questions import _constraint_lines, _open_questions
from anet_vas_smb_mcp.utils.questionnaire import walk_product


@dataclass
class InventoryContext:
    files: str = ""
    answers: str = ""
    answer_map: dict[str, Any] = field(default_factory=dict)
    facts: dict[str, Any] = field(default_factory=dict)
    product: str = "unidentified"
    code_product: str = "unidentified"
    companions: list[dict[str, Any]] = field(default_factory=list)
    dest: str = ""
    flex: bool = False
    error: str = ""
    mixed_reply: str = ""
    questions: list[dict[str, Any]] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)

    def as_lock(self) -> dict[str, Any] | str:
        if self.error:
            return self.error
        if self.mixed_reply:
            return self.mixed_reply
        return {
            "product": self.product,
            "code_product": self.code_product,
            "dest": self.dest,
            "facts": self.facts,
            "answers": self.answer_map,
            "flex": self.flex,
        }


def build_inventory_context(files: str = "", answers: str = "") -> InventoryContext:
    ctx = InventoryContext(files=files or "", answers=answers or "")
    answer_map = _parse_answers(answers) if str(answers or "").strip() else {}
    if isinstance(answer_map, str):
        ctx.error = answer_map
        return ctx
    ctx.answer_map = answer_map
    if not str(files or "").strip():
        walk = walk_product("unidentified", answer_map)
        ctx.product = walk
        ctx.dest = destination_id(walk, {}, answers=answer_map)
        ctx.flex = ctx.dest == FLEX_ID
        ctx.questions = _open_questions(walk, {}, answer_map)
        ctx.constraints = _constraint_lines({}, answer_map)
        return ctx
    parsed = _parse_files(files)
    if isinstance(parsed, str):
        ctx.error = parsed
        return ctx
    usable = [item for item in parsed if not item.get("refused")]
    if not usable:
        return ctx
    facts = _collect_facts(usable)
    mixed = mixed_tree_products(facts)
    if mixed:
        ctx.mixed_reply = mixed_tree_reply(mixed, facts)
        ctx.facts = facts
        return ctx
    code_product, _evidence, _missing = _detect_product(facts, "")
    facts["code_product"] = code_product
    companions = _detect_companions(facts, "")
    facts["companions"] = companions
    walk = walk_product(code_product, answer_map)
    dest_product = walk if walk != "unidentified" else code_product
    dest = destination_id(dest_product, facts, answers=answer_map)
    ctx.facts = facts
    ctx.code_product = code_product
    ctx.product = dest_product
    ctx.companions = companions
    ctx.dest = dest
    ctx.flex = dest == FLEX_ID
    ctx.questions = _open_questions(dest_product, facts, answer_map)
    ctx.constraints = _constraint_lines(facts, answer_map)
    return ctx


def files_lock(files: str = "", answers: str = "") -> dict[str, Any] | str:
    """Walk product and locked destination from excerpts and answers."""
    return build_inventory_context(files, answers).as_lock()
