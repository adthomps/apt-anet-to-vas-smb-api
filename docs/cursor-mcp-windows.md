# Wire `anet-vas-smb-mcp` in Cursor (Windows / Surface)

Full run-and-test steps: [`docs/run-and-test.md`](run-and-test.md). Claude and GitHub Copilot steps: [`docs/client-test-windows.md`](client-test-windows.md).

Search for **MCP**, not `mpc`.

## Where Cursor reads config

| Scope | Path |
|-------|------|
| **Project** (this repo) | `C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API\.cursor\mcp.json` |
| **User / global** | `C:\Users\sanch\.cursor\mcp.json` |

Both are valid. Project config loads when this folder is the open workspace. User config shows in every window.

## Exact clicks (Adam)

1. **File → Open Folder…** → open  
   `C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API`  
   (the repo root that contains `.cursor\mcp.json`, not a parent folder).
2. Sidebar → **Customize** → **MCPs**  
   (or gear → **Cursor Settings** → search **`MCP`**).
3. Find server name **`anet-vas-smb-mcp`** → toggle **On**.
4. If it was missing or red: **fully quit Cursor** (tray too) and reopen the same folder.
5. Debug: `Ctrl+Shift+U` → Output dropdown → **MCP Logs**.

## Prerequisites

```powershell
cd "C:\Users\sanch\Documents\Github-New\APT ANET to VAS SMB MCP API"
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m anet_vas_smb_mcp.server --help
```

## Why it may not appear under “settings options”

- Typed **`mpc`** instead of **MCP**.
- Looking only at marketplace “Add MCP” — this is a **custom local** server from `mcp.json`, listed under **Customize → MCPs**.
- Workspace not opened at the repo root.
- Config used a brittle absolute `.exe` path; project config now uses `${workspaceFolder}/.venv/Scripts/python.exe -m anet_vas_smb_mcp.server start`.
