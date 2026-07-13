---
name: restart-dev-servers
description: Restarts the local dev environment for editor-carimbo - the FastAPI backend (uvicorn, port 8000, must be restarted manually) and the Vite frontend (managed via the Preview MCP tool). Make sure to use this skill whenever about to verify a change in the browser and the servers might be down or stale, right after any backend code change (new route, model/schema change, dependency change) that needs a fresh process to take effect, whenever a health-check curl or a preview_* tool call fails or times out, or whenever the user asks to test something, see it in the browser, open the app, or explicitly asks to restart/reiniciar the servers. Don't assume a fix is verified without confirming both servers are actually up first.
---

# Restart dev servers (editor-carimbo)

This project's two dev processes are managed differently — don't treat them
the same way, and don't skip either half.

## Backend (FastAPI/uvicorn, port 8000)

**Not** managed by the Preview MCP tool — it must be restarted by hand every
time. Skipping the kill step is the most common mistake: starting a second
uvicorn on the same port just fails to bind while the stale one keeps
serving old code, which looks like nothing changed.

1. Find whatever process holds port 8000 (PowerShell tool):
   ```powershell
   Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
   ```
2. Stop it (PowerShell tool):
   ```powershell
   Stop-Process -Id <pid> -Force -ErrorAction SilentlyContinue
   ```
3. Start it again in the background (Bash tool, `run_in_background: true`),
   from the repo root:
   ```bash
   cd backend && ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000
   ```
4. Confirm it's actually serving before moving on:
   ```bash
   curl -s http://localhost:8000/api/v1/health
   ```
   Expect `{"status":"ok","service":"editor-carimbo-backend"}`. If this
   doesn't come back quickly, read the uvicorn log output before retrying —
   a stack trace there (e.g. a bad import, a schema error) is much faster to
   diagnose than repeating the restart blind.

## Frontend (Vite dev server, port 5173)

**Is** managed by the Preview MCP tool per `.claude/launch.json` (server
name `"frontend"`). Never start it with raw `npm run dev` via Bash/PowerShell
— use the preview tools so the harness tracks the process correctly:

1. `preview_list` — check if a "frontend" server is already running.
2. If it exists, `preview_stop` it first (a stale one can leave HMR in a
   confusing half-updated state).
3. `preview_start` with `name: "frontend"` to bring it back up.

## Why this project's PATH is fragile

Python and Node were installed via `winget` mid-session on this machine, so
neither the Bash tool nor the PowerShell tool picked up the new PATH
automatically (each snapshots PATH independently, and Preview's spawned
process has its own stale snapshot too — that's why `.claude/launch.json`
wraps the frontend command in a `cmd.exe /c "set PATH=...&& npm run dev"`
rather than calling `npm.cmd` directly). If you ever need to run Node or
global Python by name in a *new* PowerShell call, rebuild PATH first:

```powershell
$env:PATH = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
```

The Bash tool still won't see `node`/`npm`/global `python` after that — for
Python, always call the backend venv's own interpreter by full path
(`backend/.venv/Scripts/python.exe`) instead of relying on PATH.
