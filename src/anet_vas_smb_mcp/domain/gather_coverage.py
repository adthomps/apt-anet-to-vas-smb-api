"""Fill mixed-tree gather coverage so each represented folder can name its product.

The gather cap keeps the top payment-signal files. A mixed tree still refuses
and does not pick one product. When that cap drops a folder's product-naming
code, read more files from folders already in the gather until that folder's
code names a product. This module does not send a payment.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

from anet_vas_smb_mcp.domain.detection import _shown_primary_products
from anet_vas_smb_mcp.domain.facts import _collect_facts
from anet_vas_smb_mcp.domain.scan_rank import is_manifest_path
from anet_vas_smb_mcp.utils.scan import (
    is_code_signal_path,
    is_doc_path,
    is_expectation_path,
    is_test_path,
)

ReadItem = Callable[[dict[str, Any]], dict[str, Any] | None]
MAX_FOLDER_PROBE = 12


def top_level_folder(path: str) -> str:
    posix = str(path or "").replace("\\", "/")
    if "/" in posix:
        return posix.split("/", 1)[0]
    return "."


def _usable(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in items if not item.get("refused")]


def _folder_items(items: list[dict[str, Any]], folder: str) -> list[dict[str, Any]]:
    return [item for item in _usable(items) if top_level_folder(str(item.get("path") or "")) == folder]


def folder_names_product(items: list[dict[str, Any]], folder: str) -> bool:
    rows = _folder_items(items, folder)
    if not rows:
        return False
    return bool(_shown_primary_products(_collect_facts(rows)))


def _probe_key(row: dict[str, Any]) -> tuple[int, int, int, str]:
    path = str(row.get("path") or "")
    live = is_code_signal_path(path) and not is_test_path(path) and not is_manifest_path(path)
    code = is_code_signal_path(path)
    return (
        0 if live else 1,
        0 if code else 1,
        -int(row.get("score") or 0),
        path,
    )


def _drop_candidate(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    usable = _usable(items)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in usable:
        grouped[top_level_folder(str(item.get("path") or ""))].append(item)
    ranked: list[tuple[int, int, int, str, dict[str, Any]]] = []
    for item in usable:
        path = str(item.get("path") or "")
        folder = top_level_folder(path)
        named_before = folder_names_product(items, folder)
        remain = [row for row in items if row is not item]
        named_after = folder_names_product(remain, folder)
        if named_before and not named_after:
            continue
        if is_doc_path(path) or is_expectation_path(path):
            kind = 0
        elif is_manifest_path(path) or is_test_path(path):
            kind = 1
        else:
            kind = 2
        ranked.append((kind, -len(grouped[folder]), 0 if named_before else 1, path, item))
    if not ranked:
        return None
    ranked.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
    return ranked[0][4]


def cover_folder_products(
    candidates: list[dict[str, Any]],
    items: list[dict[str, Any]],
    limit: int,
    read_item: ReadItem,
) -> tuple[list[dict[str, Any]], bool]:
    """Read more files from represented folders until each names a product or probe ends."""
    if limit < 1 or len(candidates) <= limit:
        return items, False
    folders = {top_level_folder(str(row.get("path") or "")) for row in candidates}
    folders.discard("")
    if len(folders) <= 1:
        return items, False
    represented = {
        top_level_folder(str(item.get("path") or ""))
        for item in _usable(items)
        if str(item.get("path") or "")
    }
    seen = {str(item.get("path") or "") for item in items}
    changed = False
    by_folder: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidates:
        by_folder[top_level_folder(str(row.get("path") or ""))].append(row)
    for folder in sorted(represented):
        if folder_names_product(items, folder):
            continue
        unread = [row for row in by_folder.get(folder, []) if str(row.get("path") or "") not in seen]
        unread.sort(key=_probe_key)
        probed: list[dict[str, Any]] = []
        trial = list(_folder_items(items, folder))
        named = False
        for row in unread[:MAX_FOLDER_PROBE]:
            item = read_item(row)
            if item is None:
                continue
            path = str(item.get("path") or row.get("path") or "")
            seen.add(path)
            if item.get("refused"):
                items.append(item)
                continue
            probed.append(item)
            trial.append(item)
            if _shown_primary_products(_collect_facts(trial)):
                named = True
                break
        if not named:
            continue
        items.extend(probed)
        changed = True
        while len(_usable(items)) > limit:
            drop = _drop_candidate(items)
            if drop is None:
                break
            items = [row for row in items if row is not drop]
    return items, changed
