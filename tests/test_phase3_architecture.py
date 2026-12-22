"""Phase 3 architecture: acyclic layers and one-way imports."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "anet_vas_smb_mcp"


def _module_name(path: Path) -> str:
    rel = path.relative_to(PACKAGE.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _package_modules() -> dict[str, Path]:
    modules: dict[str, Path] = {}
    for path in PACKAGE.rglob("*.py"):
        modules[_module_name(path)] = path
    return modules


def _resolve_from(module: str, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    parts = module.split(".")
    if node.level > len(parts):
        return node.module or ""
    base = parts[: len(parts) - node.level]
    if node.module:
        base.extend(node.module.split("."))
    return ".".join(base)


def _imported_modules(module: str, path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            target = _resolve_from(module, node)
            if target:
                found.add(target)
            for alias in node.names:
                if alias.name == "*":
                    continue
                candidate = f"{target}.{alias.name}" if target else alias.name
                found.add(candidate)
    return found


def _internal_graph() -> dict[str, set[str]]:
    modules = _package_modules()
    graph: dict[str, set[str]] = {name: set() for name in modules}
    known = set(modules)
    for name, path in modules.items():
        for imported in _imported_modules(name, path):
            if imported in known:
                graph[name].add(imported)
            # Importing a submodule also loads parent packages.
            parts = imported.split(".")
            for index in range(1, len(parts)):
                parent = ".".join(parts[:index])
                if parent in known and parent != name:
                    graph[name].add(parent)
            if imported not in known:
                # `from pkg.tools import inventory_tools` names the package, then the leaf.
                prefix = imported + "."
                for candidate in known:
                    if candidate.startswith(prefix):
                        graph[name].add(candidate)
    return graph


def _cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def walk(node: str) -> None:
        visiting.add(node)
        stack.append(node)
        for nxt in sorted(graph.get(node, ())):
            if nxt in visiting:
                start = stack.index(nxt)
                cycles.append(stack[start:] + [nxt])
            elif nxt not in visited:
                walk(nxt)
        stack.pop()
        visiting.remove(node)
        visited.add(node)

    for name in sorted(graph):
        if name not in visited:
            walk(name)
    return cycles


class Phase3ArchitectureTests(unittest.TestCase):
    def test_no_circular_imports(self) -> None:
        cycles = _cycles(_internal_graph())
        self.assertEqual(cycles, [], msg="circular imports: " + "; ".join(" -> ".join(c) for c in cycles))

    def test_utils_and_domain_do_not_import_tools_or_server(self) -> None:
        forbidden_prefixes = (
            "anet_vas_smb_mcp.tools",
            "anet_vas_smb_mcp.server",
        )
        offenders: list[str] = []
        for name, path in _package_modules().items():
            if not (
                name.startswith("anet_vas_smb_mcp.utils")
                or name.startswith("anet_vas_smb_mcp.domain")
            ):
                continue
            for imported in _imported_modules(name, path):
                if imported == "anet_vas_smb_mcp.server" or imported.startswith(forbidden_prefixes):
                    offenders.append(f"{name} imports {imported}")
        self.assertEqual(offenders, [])

    def test_inventory_context_is_one_walk(self) -> None:
        from anet_vas_smb_mcp.domain.inventory_context import build_inventory_context

        files = '[{"path": "pay.py", "excerpt": "createTransactionRequest amount 12.00 currency USD"}]'
        ctx = build_inventory_context(files, '{"language": "python"}')
        self.assertFalse(ctx.error)
        self.assertFalse(ctx.mixed_reply)
        self.assertTrue(ctx.facts)
        self.assertTrue(ctx.constraints)
        self.assertEqual(ctx.as_lock()["facts"], ctx.facts)


if __name__ == "__main__":
    unittest.main()
