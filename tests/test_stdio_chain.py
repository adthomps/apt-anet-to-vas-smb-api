"""End-to-end stdio chain: start the installed console script and drive it as an MCP client.

gather_anet_excerpts -> write_discovery_report -> draft_migration_plan on the PHP
merchant eval case, over a real stdio ClientSession. Skips when the
`anet-vas-smb-mcp` console script is not on PATH (set ANET_STDIO_ALLOW_MODULE=1
to fall back to `python -m anet_vas_smb_mcp.server`). No network, no payment.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "tests" / "eval" / "corpus" / "php-merchant-acceptjs-cim-arb"


def _server_command() -> list[str] | None:
    exe = shutil.which("anet-vas-smb-mcp")
    if exe:
        return [exe]
    if os.environ.get("ANET_STDIO_ALLOW_MODULE", "").strip() == "1":
        return [sys.executable, "-m", "anet_vas_smb_mcp.server"]
    return None


def _blocks(text: str) -> list[dict]:
    out = []
    for chunk in text.split("```json\n")[1:]:
        body = chunk.split("\n```", 1)[0]
        if "anet_vas_structured" in body:
            out.append(json.loads(body))
    return out


@unittest.skipIf(_server_command() is None, "anet-vas-smb-mcp console script not on PATH")
class StdioChainTests(unittest.TestCase):
    def test_gather_report_plan_over_stdio(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        command = _server_command()
        assert command is not None
        source = str(CASE / "src")
        answers = json.loads((CASE / "expect.json").read_text(encoding="utf-8"))["answers"]

        async def chain() -> dict[str, str]:
            env = dict(os.environ)
            env["ANET_VAS_STRUCTURED"] = "1"
            params = StdioServerParameters(command=command[0], args=command[1:], env=env)
            out: dict[str, str] = {}
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = {tool.name for tool in (await session.list_tools()).tools}
                    for needed in ("gather_anet_excerpts", "write_discovery_report", "draft_migration_plan"):
                        self.assertIn(needed, tools)

                    async def call(name: str, args: dict) -> str:
                        result = await session.call_tool(name, args)
                        self.assertFalse(result.isError, f"{name} returned an error")
                        return "\n".join(getattr(block, "text", "") for block in result.content)

                    out["gather"] = await call("gather_anet_excerpts", {"source": source})
                    out["report"] = await call(
                        "write_discovery_report", {"source": source, "audience": "merchant_developer"}
                    )
                    files = []
                    for path in sorted(Path(source).rglob("*")):
                        if path.is_file() and path.name != ".env":
                            rel = path.relative_to(source).as_posix()
                            files.append({"path": rel, "excerpt": path.read_text(encoding="utf-8")})
                    out["plan"] = await call(
                        "draft_migration_plan", {"files": json.dumps(files), "answers": json.dumps(answers)}
                    )
            return out

        out = asyncio.run(asyncio.wait_for(chain(), timeout=60))
        self.assertIn("Detected product: `Accept.js`", out["gather"])
        self.assertIn("# ANET_DISCOVERY.md", out["report"])
        self.assertIn("# Migration build plan", out["plan"])
        self.assertIn("HTTP Signature is out", out["plan"])
        inventory = [b for b in _blocks(out["gather"]) if b["kind"] == "inventory"][-1]
        self.assertEqual(inventory["product"], "Accept.js")
        self.assertTrue({"CIM", "ARB"} <= set(inventory["companions"]))
        plan = [b for b in _blocks(out["plan"]) if b["kind"] == "plan"][-1]
        self.assertIn("checkout", plan["workstreams"])
        self.assertEqual(plan["open_question_ids"], [], "the case answers close every plan question")


if __name__ == "__main__":
    unittest.main()
