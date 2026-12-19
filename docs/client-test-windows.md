# Test `anet-vas-smb-mcp` with Claude and GitHub Copilot

Windows steps for the same laptop MCP test in Claude Desktop, Claude Code, and GitHub Copilot in Visual Studio Code. Cursor steps stay in [`docs/run-and-test.md`](run-and-test.md) and [`docs/cursor-mcp-windows.md`](cursor-mcp-windows.md).

This MCP is guidance only. It drafts maps, flows, samples, and code-change notes. It does not send a payment. Guidance tools need no credentials. Leave merchant id, key, and secret fields empty. Do not paste secrets into chat, a config file you commit, or this guide.

Use one client for a given test session. Leave one `anet-vas-smb-mcp` server connected in that client. A second copy can answer from an older install.

## Shared laptop prep

Do this once before any client test.

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
git pull origin main
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m anet_vas_smb_mcp.server --help
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py
```

Pass: `git log -1 --oneline` shows the current `main` commit, `--help` prints `anet-vas-smb-mcp — ANET → VAS SMB guidance/blueprint MCP`, unittest exits 0, and smoke exits 0.

The server command every client must start is the checkout venv:

```text
C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API\.venv\Scripts\python.exe -m anet_vas_smb_mcp.server start
```

Quote that path. The folder name has spaces. Open the guidance repo folder in the client when the client needs a workspace. The SIM folder to scan stays separate:

```text
C:\Users\sanch\Documents\Github-New\sim-sandbox-demo
```

Do not assume a folder named `ANET Demos`.

## Claude Desktop

1. Install the editable venv from the shared prep.
2. In Claude Desktop, open **Settings → Developer → Edit Config**. On Windows the file is `%APPDATA%\Claude\claude_desktop_config.json`.
3. Merge this server into the existing file. Keep any other servers already listed. Do not replace unrelated settings.

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "command": "C:\\Users\\sanch\\Documents\\Github-New\\APT ANET to VAS SMB MCP API\\.venv\\Scripts\\python.exe",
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

Run the add command in PowerShell, outside a `claude` session. `--scope user` keeps one registration for this laptop.

```powershell
claude mcp add --scope user --transport stdio anet-vas-smb-mcp -- "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API\.venv\Scripts\python.exe" -m anet_vas_smb_mcp.server start
claude mcp list
```

Pass: `claude mcp list` shows `anet-vas-smb-mcp` connected.

Then:

1. `cd` to the guidance repo, or to the SIM folder you are about to scan.
2. Start `claude`.
3. Run `/mcp` and confirm `anet-vas-smb-mcp` is connected.
4. Ask Claude to read `skills/anet-to-vas-smb-move/SKILL.md` from the guidance repo, or to read the MCP resource `skill://anet-to-vas-smb-move`.

Claude Code also picks up `.claude/agents/` when the guidance repo is the working folder. Those subagents are optional for this smoke. The skill still owns tool order.

If an older registration exists, remove it and add the current venv path again:

```powershell
claude mcp remove anet-vas-smb-mcp
```

## GitHub Copilot in Visual Studio Code

Open this folder in VS Code:

```text
C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API
```

Select Copilot in the chat session. Current VS Code Copilot reads a personal file at `%USERPROFILE%\.copilot\mcp-config.json`, or a workspace-root `.mcp.json`. Those files use a top-level `mcpServers` object.

For this laptop, prefer the personal file so the venv path stays off git:

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "type": "stdio",
      "command": "C:\\Users\\sanch\\Documents\\Github-New\\APT ANET to VAS SMB MCP API\\.venv\\Scripts\\python.exe",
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

Some VS Code builds still show the older `.vscode/mcp.json` file with a top-level `servers` object and a **Start** button. That file uses a different shape from the Copilot `mcpServers` file. If your VS Code only offers `.vscode/mcp.json`, use this local file and do not commit it (`.vscode/` is gitignored):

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
5. For the laptop SIM scan, give the client this explicit path and tell it not to open `.dev.vars`:

```text
C:\Users\sanch\Documents\Github-New\sim-sandbox-demo
```

Ask it to call `gather_anet_excerpts` with that path, then follow the skill order. Pass: inventory names SIM from the code and locks Unified Checkout. Open questions stay open until you answer them.

The full fixture ladder is [`docs/laptop-demo-ladder-runbook.md`](laptop-demo-ladder-runbook.md). Human Sandbox sales stay in [`docs/sandbox-payment-spot-check.md`](sandbox-payment-spot-check.md). The MCP never sends those payments.

## Pass and fail

| Check | Pass | Fail |
| --- | --- | --- |
| Shared prep | Current `main`, venv help banner, unittest and smoke exit 0 | Old checkout, import error, or a failing test |
| Client connection | One `anet-vas-smb-mcp` connected; tools listed | Missing server, failed start, or tools absent after reload |
| Identity | JWT only; HTTP Signature out | Stale September 2026 paragraph, or HTTP Signature offered |
| SIM map | Unified Checkout locked | Simple Checkout, Pay by Link, or empty mapping |
| SIM gather | Explicit SIM path; product from code | Guessed folder, or a scan of `.dev.vars` |
| Payment | No payment sent by the MCP or the client during this smoke | Any live charge from the MCP |

## Do not

- Do not commit a client config that holds a merchant id, key, secret, or GitHub token.
- Do not point gather at a guessed folder.
- Do not treat a green unittest or smoke run as the laptop ladder.
- Do not leave Cursor, Claude, and Copilot all connected to different installs during one comparison. Test one client, record the result, then switch.
