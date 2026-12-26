# Install and connect

The server is a Python package with dependencies `mcp` and `pydantic`, and a command, `anet-vas-smb-mcp`. It runs over stdio and needs no credentials for guidance tools.

## Install

Pick one. Python 3.10 or newer is required.

| Method | Command | When |
| --- | --- | --- |
| pipx from GitHub | `pipx install git+https://github.com/adthomps/apt-anet-to-vas-smb-api` | Works today, no PyPI release needed |
| uvx from GitHub | `uvx --from git+https://github.com/adthomps/apt-anet-to-vas-smb-api anet-vas-smb-mcp start` | Run without installing |
| pipx from PyPI | `pipx install anet-vas-smb-mcp` | After the first PyPI release |
| uvx from PyPI | `uvx anet-vas-smb-mcp start` | After the first PyPI release |
| Editable checkout | `pip install -e .` in a venv | Working on this repo (see `docs/run-and-test.md`) |

If the repository is private, the GitHub installs need your own Git credentials on that machine.

Check it: `anet-vas-smb-mcp --help`.

The installed package carries the skill (`skills/anet-to-vas-smb-move`) and all catalogs, so MCP resources such as `skill://anet-to-vas-smb-move` work without a checkout.

## Connect a client

### Cursor (`.cursor/mcp.json` or `%USERPROFILE%\.cursor\mcp.json`)

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "type": "stdio",
      "command": "anet-vas-smb-mcp",
      "args": ["start"]
    }
  }
}
```

With uvx instead of an install: `"command": "uvx", "args": ["anet-vas-smb-mcp", "start"]`.

### Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "command": "anet-vas-smb-mcp",
      "args": ["start"]
    }
  }
}
```

### Claude Code

```bash
claude mcp add anet-vas-smb-mcp -- anet-vas-smb-mcp start
```

Claude Code also picks up the subagents in `.claude/agents/` when you work inside this repository. To use them in a merchant's repository, copy `.claude/agents/*.md` into that repository's `.claude/agents/` (or `~/.claude/agents/` for all projects). This repo also publishes the move skill at `.claude/skills/anet-to-vas-smb-move/`. To load it in another repository, copy that folder into `~/.claude/skills/`.

On a Windows checkout, Claude Desktop and Claude Code should start the checkout venv, not a bare `anet-vas-smb-mcp` command, until that command is on `PATH`. The checkout venv command and the smoke checks are in [`docs/client-test-windows.md`](client-test-windows.md).

### OpenAI Codex (`~/.codex/config.toml` or `.codex/config.toml`)

```toml
[mcp_servers.anet-vas-smb-mcp]
command = "anet-vas-smb-mcp"
args = ["start"]
```

Codex loads the move skill from `.agents/skills/anet-to-vas-smb-move/`. `AGENTS.md` tells Codex to connect this server and load that skill.

### Grok (`~/.grok/config.toml` or `.grok/config.toml`)

```toml
[mcp_servers.anet-vas-smb-mcp]
command = "anet-vas-smb-mcp"
args = ["start"]
```

Or: `grok mcp add anet-vas-smb-mcp -- anet-vas-smb-mcp start`. Grok loads the move skill from `.agents/skills/anet-to-vas-smb-move/`.

### GitHub Copilot in Visual Studio Code

Current VS Code Copilot reads `%USERPROFILE%\.copilot\mcp-config.json` or a workspace-root `.mcp.json`. Both use a top-level `mcpServers` object. Point `command` at the installed `anet-vas-smb-mcp` command, or at the checkout venv Python with `-m anet_vas_smb_mcp.server start`. Copilot also loads the move skill from `.github/skills/anet-to-vas-smb-move/` and `.agents/skills/anet-to-vas-smb-move/`. Windows client steps, including the older `.vscode/mcp.json` shape if that is what the editor still shows, are in [`docs/client-test-windows.md`](client-test-windows.md). Do not commit a config that holds secrets.

## Options

- `--data-dir PATH`: where logs go (default `~/.anet_vas_smb_mcp/`).
- `--enable-logging`: write a log file. Logs never go to stdout.
- `--transport streamable-http`: read-only HTTP mode. Local scans, `apply_file_writes`, `read_move_state`, `save_move_state`, and local propose diffs stay disabled. Put this server behind reverse-proxy authentication before exposing it. `ANET_VAS_SMB_GITHUB_TOKEN` is ignored in this mode unless `ANET_VAS_SMB_HTTP_ALLOW_GITHUB_TOKEN=1`.
- `--host HOST` and `--port PORT`: bind address for `--transport streamable-http` (defaults `127.0.0.1` and `8000`). A non-loopback host prints a stderr warning to front the server with reverse-proxy authentication.

## Network use

Guidance tools work offline and need no merchant JWT secrets in the MCP environment. This MCP makes no authenticated VAS call. After Sandbox keys exist, the developer proves them with their own code, the official REST Client SDK, or `python scripts/verify_sandbox_credentials.py --confirm yes`. That script is not an MCP tool. It sends one signed, read-only `GET /reporting/v3/report-definitions` to the Sandbox host `https://apitest.visaacceptance.com`, signed with the shared-secret JWT keys in `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, and `VAS_SMB_SECRET_KEY`. It refuses Production and any other host, never sends a payment, and never prints secret values. The P12 and REST Client SDK forms are not supported in that script yet. A 403 usually means the Reporting product is not enabled on the Sandbox account; the keys likely work. `gather_anet_excerpts` and `write_discovery_report` fetch a public GitHub URL when you give one; they do not call VAS.

## Scanning a folder or repo

Ask the assistant to scan a folder or GitHub repository for the Authorize.Net integration. If you don't name one, the server asks: it offers the folder open in your editor, shows a short form, or has the assistant ask you. It never guesses.

### GitHub repositories

- A URL without a branch (`https://github.com/owner/repo`) scans the repository's default branch, read from the GitHub API. If that lookup fails, `main` is tried, then `master`.
- Without a token, gather reads public GitHub repositories only. Private repositories and higher rate limits need the dedicated opt-in variable `ANET_VAS_SMB_GITHUB_TOKEN` in the MCP server's environment. Ambient `GITHUB_TOKEN` and `GH_TOKEN` are not used. A read-only, fine-grained token scoped to the one repository (Contents: read) is enough. The token is sent only to `api.github.com` and `raw.githubusercontent.com` over https, is stripped on redirects, and is never printed; the gather reply says only `authenticated: yes` or `authenticated: no`.
- Without that opt-in token, a private repository answers 404 or 403; the reply says to set `ANET_VAS_SMB_GITHUB_TOKEN` or to clone the repository and scan the local folder. A rate-limit answer names the reset time.

```json
{
  "mcpServers": {
    "anet-vas-smb-mcp": {
      "command": "anet-vas-smb-mcp",
      "args": ["start"],
      "env": { "ANET_VAS_SMB_GITHUB_TOKEN": "<read-only token, kept in your client's secret settings>" }
    }
  }
}
```

Do not commit a config file that holds the token.

## Local build and tests

This repository does not use GitHub Actions. Merge on GitHub, then run the build and tests in Visual Studio Code from the repository root.

Windows:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\smoke_mcp_tools.py
.\.venv\Scripts\python.exe -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
.\.venv\Scripts\python.exe -m pip install build
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\python.exe scripts\check_dist.py dist
```

Linux or macOS:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/smoke_mcp_tools.py
.venv/bin/python -m tests.eval.run --report eval.json --baseline tests/eval/baseline.json
.venv/bin/python -m pip install build
.venv/bin/python -m build
.venv/bin/python scripts/check_dist.py dist
```

These commands do not send a payment.

## Releasing (maintainers)

1. Bump `version` in `pyproject.toml` and `src/anet_vas_smb_mcp/__init__.py`, and add a CHANGELOG entry.
2. Run the local build and tests above in Visual Studio Code.
3. Merge to `main` on GitHub, then push a tag `v<version>` (for example `v0.8.0`) if you still tag releases.
4. Publish the wheel from that local `dist/` build. A tag push no longer starts a GitHub Actions release.
