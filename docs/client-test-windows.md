# Test `anet-vas-smb-mcp` with Claude and GitHub Copilot

Windows steps for the same MCP client test in Claude Desktop, Claude Code, and GitHub Copilot in Visual Studio Code. Linux and macOS use the same identity check and SIM smoke; point `command` at `.venv/bin/python` or the installed `anet-vas-smb-mcp` command. Cursor steps stay in [`docs/run-and-test.md`](run-and-test.md) and [`docs/cursor-mcp-windows.md`](cursor-mcp-windows.md).

This MCP is guidance only. It drafts maps, flows, samples, and code-change notes. It makes no authenticated VAS call and does not send a payment. Guidance tools need no credentials. Leave merchant id, key, and secret fields empty. Do not paste secrets into chat, a config file you commit, or this guide.

Use one client for a given test session. Leave one `anet-vas-smb-mcp` server connected in that client. A second copy can answer from an older install.

Sample demos live only at https://github.com/adthomps/anet-demo-samples. In-repo `examples/` folders are CI fixtures. They are not that demo set.

## Shared Windows prep

Do this once before any client test. Work from the guidance repository root. Quote the checkout path if it contains spaces.

```powershell
git pull origin main
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m anet_vas_smb_mcp.server --help
.\.venv\Scripts\python.exe scripts\sync_skills.py --check
.\.venv\Scripts\python.exe -m ruff check src tests scripts
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py
.\.venv\Scripts\python.exe -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
```

This repository does not run GitHub Actions. Pass: `git log -1 --oneline` shows the current `main` commit, `--help` prints `anet-vas-smb-mcp — ANET → VAS SMB guidance/blueprint MCP`, and skill sync, ruff, unittest, smoke, and eval all exit 0.

The server command every client must start is the checkout venv Python with `-m anet_vas_smb_mcp.server start`. On Windows that executable is `.venv\Scripts\python.exe` under the guidance repository root. Use the absolute path of that file in clients that do not expand `${workspaceFolder}`. Open the guidance repo folder in the client when the client needs a workspace.

The SIM sample to scan is:

```text
https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo
```

Do not assume a folder named `ANET Demos`. Do not point the sample-demo scan at an in-repo `examples/` folder.

## Claude Desktop

1. Install the editable venv from the shared prep.
2. In Claude Desktop, open **Settings → Developer → Edit Config**. On Windows the file is `%APPDATA%\Claude\claude_desktop_config.json`.
3. Merge this server into the existing file. Keep any other servers already listed. Do not replace unrelated settings. Replace `<checkout-venv-python>` with the absolute path of `.venv\Scripts\python.exe` in the guidance checkout.

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "command": "<checkout-venv-python>",
      "args": ["-m", "anet_vas_smb_mcp.server", "start"]
    }
  }
}
```

4. Fully quit Claude Desktop and start it again.
5. Open a new chat. Confirm `anet-vas-smb-mcp` is connected and its tools are listed.
6. If the server is missing, check `%APPDATA%\Claude\logs\mcp.log` and `mcp-server-anet-vas-smb-mcp.log`. The command must be the absolute venv Python path.

Claude Desktop does not load Cursor project config. This file is the connection.

## Claude Code

Run the add command in PowerShell, outside a `claude` session. `--scope user` keeps one registration for this Windows user. Replace `<checkout-venv-python>` with the absolute path of `.venv\Scripts\python.exe`.

```powershell
claude mcp add --scope user --transport stdio anet-vas-smb-mcp -- "<checkout-venv-python>" -m anet_vas_smb_mcp.server start
claude mcp list
```

Pass: `claude mcp list` shows `anet-vas-smb-mcp` connected.

Then:

1. Start from the guidance repo, or from a clone of the sample-demo repository you are about to scan.
2. Start `claude`.
3. Run `/mcp` and confirm `anet-vas-smb-mcp` is connected.
4. Ask Claude to read `skills/anet-to-vas-smb-move/SKILL.md` from the guidance repo, or to read the MCP resource `skill://anet-to-vas-smb-move`.

Claude Code also picks up `.claude/agents/` when the guidance repo is the working folder. Those subagents are optional for this smoke. The skill still owns tool order.

If an older registration exists, remove it and add the current venv path again:

```powershell
claude mcp remove anet-vas-smb-mcp
```

## GitHub Copilot in Visual Studio Code

Open the guidance repository root in VS Code. Select Copilot in the chat session. Current VS Code Copilot reads a personal file at `%USERPROFILE%\.copilot\mcp-config.json`, or a workspace-root `.mcp.json`. Those files use a top-level `mcpServers` object.

Prefer the personal file so the venv path stays off git. Replace `<checkout-venv-python>` with the absolute path of `.venv\Scripts\python.exe`:

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "type": "stdio",
      "command": "<checkout-venv-python>",
      "args": ["-m", "anet_vas_smb_mcp.server", "start"]
    }
  }
}
```

You can also add the same command from **Chat: Open Customizations → MCP Servers → Add Server**, choose **Command (stdio)**, and save it to **Global → Copilot Global**.

Then:

1. Reload the VS Code window after a pull or venv reinstall.
2. Confirm `anet-vas-smb-mcp` is listed and started.
3. In Copilot Chat, ask it to call `get_guidance_identity`. Expand the tool call. A reply with no tool call does not pass.
4. Ask Copilot to read the MCP resource `skill://anet-to-vas-smb-move`, or to read `skills/anet-to-vas-smb-move/SKILL.md`.

Do not commit `%USERPROFILE%\.copilot\mcp-config.json`. Do not put secrets in that file.

Some VS Code builds still show the older `.vscode/mcp.json` file with a top-level `servers` object and a **Start** button. That file uses a different shape from the Copilot `mcpServers` file. If your VS Code only offers `.vscode/mcp.json`, use this uncommitted file (`.vscode/` is gitignored):

```json
{
  "servers": {
    "anet-vas-smb-mcp": {
      "type": "stdio",
      "command": "${workspaceFolder}/.venv/Scripts/python.exe",
      "args": ["-m", "anet_vas_smb_mcp.server", "start"]
    }
  }
}
```

That relative command works only when the open folder is the guidance repo. Click **Start**, then confirm the tools in Copilot Chat.

## Same smoke in every client

After the client shows one current server, run the same checks used in Cursor.

1. Ask the client to load the router skill and call `get_guidance_identity` first. Quote the auth paragraph. It must say JWT only and that HTTP Signature is out. `shared_secret` is a JWT form. Optional MLE is treated as required ahead of March 1, 2027. If the paragraph mentions September 2026, or says HTTP Signature is fine for a sandbox proof of concept, stop and reconnect the current checkout.
2. Call `map_anet_concept` with `SIM`. Pass: locked destination is Unified Checkout. Flex only if Unified Checkout cannot do the job shown in the code.
3. Call `get_field_map` with `SIM`. Pass: the table includes `x_tran_key` and Unified Checkout replacements.
4. Call `get_integration_flow` with flow `aim` and environment `sandbox`. Pass: VAS Sandbox host `https://apitest.visaacceptance.com` and `POST /pts/v2/payments`. The Sandbox flow must not use the VAS Production host or an Authorize.Net host as the VAS destination.
5. For the SIM sample scan, give the client this explicit GitHub URL and tell it not to open `.dev.vars`:

```text
https://github.com/adthomps/anet-demo-samples/tree/main/sim-sandbox-demo
```

Ask it to call `gather_anet_excerpts` with that URL, then follow the skill order. Pass: inventory names SIM from the code and locks Unified Checkout. Open questions stay open until you answer them.

The full fixture ladder is [`docs/sample-demo-ladder-runbook.md`](sample-demo-ladder-runbook.md). Sandbox sales stay in [`docs/sandbox-payment-spot-check.md`](sandbox-payment-spot-check.md). The MCP never sends those payments.

## Pass and fail

| Check | Pass | Fail |
| --- | --- | --- |
| Shared prep | Current `main`, venv help banner, skill sync, ruff, unittest, smoke, and eval exit 0 | Old checkout, import error, or a failing local command |
| Client connection | One `anet-vas-smb-mcp` connected; tools listed | Missing server, failed start, or tools absent after reload |
| Identity | JWT only; HTTP Signature out | Stale September 2026 paragraph, or HTTP Signature offered |
| SIM map | Unified Checkout locked | Simple Checkout, Pay by Link, or empty mapping |
| SIM gather | Explicit sample-demo GitHub URL; product from code | Guessed folder, in-repo `examples/` as the sample set, or a scan of `.dev.vars` |
| Payment | No payment sent by the MCP or the client during this smoke | Any live charge from the MCP |

## Do not

- Do not commit a client config that holds a merchant id, key, secret, or GitHub token.
- Do not point gather at a guessed folder.
- Do not treat a green unittest or smoke run as the sample-demo ladder.
- Do not leave Cursor, Claude, and Copilot all connected to different installs during one comparison. Test one client, record the result, then switch.
