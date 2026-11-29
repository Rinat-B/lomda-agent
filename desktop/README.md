# Lomda Builder: desktop app (Track B)

The same agent as the CLI, in a window. React (Vite) in a Tauri shell; the agent itself runs as
`agent.exe --serve`, a local FastAPI server (`agent/api/`) that Tauri starts on a free port and stops on exit.
The design is in [docs/desktop_plan.md](../docs/desktop_plan.md).

## Install

Download the `lomda-desktop-installer` artifact from the
[desktop workflow](../.github/workflows/desktop.yml) run, unzip it and run the `..._x64-setup.exe`
(a per-user install, no admin rights). Windows SmartScreen may warn about an unsigned installer:
"More info" -> "Run anyway". Open **Settings** in the app and paste your OpenRouter key once.

## Run from source (development)

```powershell
# the API with the test fake model: no key, no cost
.venv\Scripts\python -m agent.cli --serve --fake-llm --port 8765

# the UI with hot reload (needs Node.js 20+), proxied to the API on port 8765
cd desktop
npm install
npm run dev          # http://localhost:5173
```

Without Node: build the UI once (`npm run build`, or download the `ui-dist` artifact into
`desktop/ui/dist`) and open `http://127.0.0.1:8765/`: the API serves the built UI itself.
`desktop/scripts/screenshots.py` walks through a whole lesson in Edge and saves screenshots to
`evals/results/desktop/`.

With the real models: drop `--fake-llm` and set `OPENROUTER_API_KEY` (or save it in Settings).

## What is different from the CLI

| | CLI (`agent.exe`) | Desktop |
| --- | --- | --- |
| Progress | `[INFO] Entering Node` lines | the same lines, streamed (SSE) to a status band and the top bar |
| Files | `/add <path>`, or a path in a message | drag files onto the window, or the attach button |
| Gates | `[Y/N + comment]`, free text | cards with Approve / Change / Back / Ask, and free text in the chat box |
| HITL (code run, writing files, cost cap) | `[Y/N]` | a dialog with Yes / No |
| Gate 2 motif, unverified web facts | numbers typed in | radio buttons and check boxes |
| Gate 3 preview, saved lesson | opens the default browser | an iframe inside the app |
| `/cost`, `/mcp`, `/model` | commands | the side panel (cost by step and model, MCP servers with a credentials field, profile switch after a confirmation) |
| `/summary` | writes a text file after `[Y/N]` | "Create conversation summary" downloads the file |
| `/resume`, `/new`, `help` | commands | toolbar buttons |
| OpenRouter key | `.env` or a hidden prompt | Settings; saved in the app's config folder (`%APPDATA%\com.lomda.desktop\settings.json`), passed to the sidecar as `OPENROUTER_API_KEY` |

Everything else is the CLI's own code: the graph, the gates, the checkers, the cost cap, `/resume`
across restarts, and the output folder (`output/` next to `agent.exe`, inside the install folder).

## Build

`.github/workflows/desktop.yml` on `windows-latest`: tests, `scripts/build.ps1`, a smoke test of
`agent.exe --serve`, the exe copied to `src-tauri/binaries/agent-<target triple>.exe`, icons from
`src-tauri/app-icon.png`, `tauri-action` (NSIS), the installer uploaded as an artifact. Until the branch is
merged, a push to `desktop` runs it (the installer only when the commit message contains `[build]`);
after the merge, run it by hand (workflow_dispatch).
