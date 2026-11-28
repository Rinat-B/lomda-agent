# Desktop App (Track B): plan

Goal: the same agent as the CLI, with a desktop UI. React (Vite) in a Tauri window; the agent
runs as a local FastAPI server started by `agent.exe --serve`. One exe for both modes.

## Architecture

```
Tauri window (desktop/src-tauri, Rust)
  - picks a free port, starts binaries/agent.exe --serve --port N (externalBin)
  - passes OPENROUTER_API_KEY (from settings.json in the app config dir), LOMDA_SETTINGS_FILE, LOMDA_PARENT_PID
  - kills the sidecar on exit; the sidecar also exits when the parent PID is gone
  - exposes one command, api_port, to the page
      |
React UI (desktop/ui) --HTTP + SSE--> FastAPI sidecar (agent/api) --> the same graph, session,
                                       CommandHandler, MCPManager, store as the CLI
```

The sidecar reuses the CLI's code path instead of a second implementation:

- A run is `agent.cli.run_question` / `agent.cli.run_graph` in one worker thread. Only one run at a time
  (a desktop app has one user).
- All console output goes through `agent.console.show`; in serve mode it is replaced by a sink that turns
  each line into an event (no change to console.py, whose bidi logic is frozen):
  `[INFO] Entering Node: x` -> `node`, `[ERROR] ...` -> `error`, `[COST] ...` -> `cost_line`,
  Markdown -> `markdown`, anything else -> `line` (with its style: warning / success).
- `agent.cli.ask_gate` is replaced in serve mode by `agent.api.gates.ApiGates.ask_gate`: it emits a `gate`
  event with the interrupt value (structured) plus the Markdown the CLI would print, then blocks the
  worker thread until the UI answers. It returns the same resume values the CLI's `ask_gate` returns
  and raises the same exceptions (`GoBack`, `CostPause`, `GateExit`), so `run_graph` handles
  going back, cancelling, the cost pause, the history, the cost line and the saved lesson unchanged.
- `agent.cli.open_preview` is replaced by an event with a URL the UI shows in an iframe.

### How an interrupt becomes a gate card

LangGraph pauses with `interrupt(request)` and the checkpoint is saved. `run_graph` reads
`snapshot.interrupts[0].value` and calls `ask_gate(request, ...)`. The API version:

1. builds `{"id", "gate", "kind", "markdown", "request", "preview_url", "back_targets"}`:
   - `kind = "review"` for topics / structure / review (card with approve / change / back / ask),
   - `kind = "type"`, `"clarify"`: small cards,
   - `kind = "yesno"` for write_files, browser_check, cost_cap (HITL modal),
   - `kind = "confirm"` when the request carries a proposal (going back, cancelling): modal.
2. emits it as an SSE `gate` event and keeps it as the pending gate (`GET /api/state` returns it, so a
   reloaded page shows it again);
3. waits on a queue. `POST /api/gate` puts the answer there and the worker maps it:

| UI action | resume value / effect |
| --- | --- |
| approve | `{"approved": true, "feedback": ""}` (+ `accepted_facts`, `motif_choice` at gate 2); `{"confirm": true}` at type / yesno gates; `{"accept": true}` at clarify |
| change + text | `{"approved": false, "feedback": text}`; `{"confirm": false}` at the type gate |
| ask + text | `{"text": text}` (classified by the gate node, as free text in the CLI) |
| back + target | the UI first gets the proposal text (`describe_proposal`), confirms, then the worker raises `GoBack(target, change)` |
| yes / no | `{"confirm": bool}`; N at a cost gate with no lesson yet raises `CostPause` (paused for resume) |
| pause | raises `GateExit`: the conversation stays at the gate for resume |

A chat message sent while a gate waits is the gate's free text (as typing at the CLI gate).

### Streaming (SSE)

`GET /api/events` is a `text/event-stream`. Every event has an increasing `id`; the browser's
EventSource sends `Last-Event-ID` on reconnect and gets only what it missed (the last 2000 events are kept).
Types: `node`, `line`, `markdown`, `error`, `gate`, `gate_closed`, `cost`, `cost_line`, `preview`,
`lesson_saved`, `files`, `run_started`, `run_finished`. A comment line every 15 s keeps the stream open.
`cost` is sent after every model call (the session's `record_usage` is wrapped).

## Endpoints (all under /api)

| Method + path | What |
| --- | --- |
| GET /health | ready check for Tauri / the UI |
| GET /state | busy, pending gate, files, profile, cost totals, fake mode, key set |
| GET /events | SSE |
| POST /sessions/new | new conversation (`/new`) |
| GET /sessions | paused conversations (`/resume` list) |
| POST /sessions/resume | `{thread_id}`: restore and continue |
| POST /message | `{text}`: a request (or the free text of a waiting gate) |
| POST /files | multipart upload (`/add`): saved under data/uploads, read through MCP, injection_guard |
| GET /files | the conversation's files (`/files`) |
| POST /gate | `{action, text?, target?, accepted_facts?, motif_choice?}` |
| GET /gate/back | `?target=`: the proposal text for going back |
| GET /cost | totals, by node, by model (`/cost`) |
| GET /summary | the summary text file as a download (`/summary`) |
| GET /mcp | servers, status, tools, auth needed / set (`/mcp`) |
| POST /mcp/auth | `{name, secret}` (`/mcp auth`) |
| GET /help | the help text (Markdown) |
| GET /model | the active profile, the models of each role, the profiles and what each costs |
| POST /model | `{profile}` after the UI's [Y/N] |
| GET, POST /settings | whether a key is set; save the OpenRouter key |
| GET /preview/..., /output/... | the gate-3 preview and saved lessons, for the iframe |

All user-facing text comes from `agent/assets/messages_he.json` (the UI imports the same file at build
time; its own strings are under the `desktop` key).

## Fake model

`agent.exe --serve --fake-llm` (from source: `python -m agent.cli --serve --fake-llm`) installs the
pytest fake model (`tests/test_lesson_flow.FakeModel`), turns off web search, and skips the OpenRouter
model check. Nothing is paid. It needs the tests folder, so it works from source, not from the exe.

## Settings (the OpenRouter key)

Stored in `settings.json` in the app's config folder (`%APPDATA%\<app id>\` in Tauri;
`LOMDA_SETTINGS_FILE` overrides it). Not in the repo. Tauri reads it at start and passes the key to the sidecar
as `OPENROUTER_API_KEY`; saving in the settings screen writes the file and sets the variable in the
running sidecar, so no restart is needed.

## Tauri and the build

- `desktop/src-tauri`: Tauri 2, `tauri-plugin-shell`, `bundle.externalBin = ["binaries/agent"]`,
  NSIS (per-user install, so `data/` and `output/` next to the exe are writable).
- Drag and drop: the window's `dragDropEnabled` is off, so HTML5 drop events reach React, which
  uploads the files.
- No local Tauri or Node build (no Rust or Node on this machine). `.github/workflows/desktop.yml`
  (windows-latest, `workflow_dispatch`): tests, `scripts/build.ps1`, copy `agent.exe` to
  `binaries/agent-x86_64-pc-windows-msvc.exe`, `tauri-action`, installer as an artifact. A second job
  builds only the UI (`ui-dist` artifact) for checking in the browser against `--serve --fake-llm`.

## Changes to core files (kept small)

- `agent/cli.py`: `--serve`, `--port`, `--fake-llm` flags; `--serve` calls `agent.api.server.serve`.
- `agent/assets/messages_he.json`: a `desktop` section (UI strings) and `api` error strings.
- `requirements.txt`: fastapi, uvicorn, python-multipart.
- `scripts/build.ps1`: `--collect-submodules uvicorn` and the API modules as hidden imports.

## Risks

- PyInstaller and uvicorn's string imports: handled with `--collect-submodules`.
- The Tauri build is only checked in CI (3 attempts, then stop and log).
