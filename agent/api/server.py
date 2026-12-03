"""FastAPI app for the desktop app: `agent.exe --serve --port N [--fake-llm]`.

Endpoints are listed in docs/desktop_plan.md. Every user-facing text comes from messages_he.json.
"""

import os
import sys
import threading
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.api.events import sse_stream
from agent.api.runtime import Busy, Runtime
from agent._version import __version__
from agent.api.gates import answer_label
from agent.messages import msg, msg_or_none

DEFAULT_PORT = 8765
# The Tauri page (tauri.localhost on Windows) and the Vite dev server call the API.
ALLOWED_ORIGINS = ["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost",
                   "http://localhost:5173", "http://127.0.0.1:5173"]
MAX_UPLOAD_BYTES = 200 * 1024 * 1024


def _error(status: int, key: str, **kw) -> JSONResponse:
    return JSONResponse({"ok": False, "error": key, "message": msg(f"desktop.errors.{key}", **kw)}, status_code=status)


class MessageIn(BaseModel):
    text: str


class GateIn(BaseModel):
    action: str
    gate_id: int | None = None
    text: str | None = None
    target: str | None = None
    choice: str | None = None  # a button of a choice modal (free models busy) or the clarify card's files option
    accepted_facts: list[str] | None = None
    motif_choice: int | None = None


class ResumeIn(BaseModel):
    thread_id: str


class AuthIn(BaseModel):
    name: str
    secret: str


class ModelIn(BaseModel):
    profile: str


class SettingsIn(BaseModel):
    openrouter_api_key: str


def ui_dir() -> Path | None:
    """The built UI (desktop/ui/dist), served at / so the browser can use the app without Vite."""
    explicit = os.getenv("LOMDA_UI_DIR")
    candidates = [Path(explicit)] if explicit else []
    candidates.append(Path(__file__).resolve().parent.parent.parent / "desktop" / "ui" / "dist")
    return next((c for c in candidates if (c / "index.html").is_file()), None)


def create_app(runtime: Runtime) -> FastAPI:
    from agent import llm
    from agent.persistence import data_dir, output_dir
    from agent.session import SUPPORTED_EXTENSIONS

    app = FastAPI(title="lomda-agent", docs_url=None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"],
                       expose_headers=["Content-Disposition"])
    app.state.runtime = runtime

    @app.get("/api/health")
    def health():
        return {"ok": True, "fake": runtime.fake, "version": __version__}

    @app.get("/api/state")
    def state():
        from agent.api import settings

        return {
            "busy": runtime.busy(),
            "gate": runtime.gates.pending,
            "files": runtime.files(),
            "totals": runtime.totals(),
            "profile": llm.active_profile(),
            "fake": runtime.fake,
            "key_set": bool(os.getenv(settings.KEY_ENV)) or runtime.fake,
            "thread_id": runtime.session.thread_id,
            "last_event": runtime.bus.last_id,
        }

    @app.get("/api/events")
    def events(request: Request, after: int | None = None):
        last = request.headers.get("last-event-id")
        start = after if after is not None else (int(last) if last and last.isdigit() else 0)
        return StreamingResponse(sse_stream(runtime.bus, start, app.state.stop), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---- conversations ---------------------------------------------------------------------------
    @app.post("/api/sessions/new")
    def new_session():
        try:
            runtime.new()
        except Busy:
            return _error(409, "busy")
        return {"ok": True, "thread_id": runtime.session.thread_id}

    @app.get("/api/sessions")
    def sessions():
        from agent.persistence import paused_conversations

        return {"sessions": [{
            "thread_id": p.thread_id,
            "date": p.paused_at.strftime("%d.%m.%Y %H:%M"),
            "files": p.files,
            "gate": p.gate,
            "gate_label": msg_or_none(f"gate.names.{p.gate}") or p.gate,
        } for p in paused_conversations(runtime.graph, runtime.store)]}

    @app.post("/api/sessions/resume")
    def resume(body: ResumeIn):
        try:
            found = runtime.resume(body.thread_id)
        except Busy:
            return _error(409, "busy")
        return {"ok": True} if found else _error(404, "no_session")

    # ---- messages, files, gates --------------------------------------------------------------------
    @app.post("/api/message")
    def message(body: MessageIn):
        if not body.text.strip():
            return _error(400, "empty_text")
        try:
            return {"ok": True, "handled_as": runtime.message(body.text)}
        except Busy:
            return _error(409, "busy")

    @app.get("/api/files")
    def files():
        return {"files": runtime.files(), "extensions": list(SUPPORTED_EXTENSIONS)}

    @app.post("/api/files")
    def upload(files: list[UploadFile] = File(...)):
        results = []
        for f in files:
            content = f.file.read(MAX_UPLOAD_BYTES + 1)
            if len(content) > MAX_UPLOAD_BYTES:
                results.append({"name": f.filename, "added": False, "message": msg("desktop.errors.too_big")})
                continue
            try:
                added = runtime.add_upload(f.filename or "file", content)
            except Busy:
                return _error(409, "busy")
            results.append({"name": f.filename, "added": added})
        return {"ok": all(r["added"] for r in results), "results": results, "files": runtime.files()}

    @app.post("/api/fake/busy")
    def fake_busy(times: int = 1, where: str = "any"):
        """--fake-llm only: a fake 429 for the next calls (screenshots of the busy modal and the resume)."""
        if not runtime.fake:
            return _error(404, "fake_only")
        from agent.api.fake_llm import arm_busy

        arm_busy(times, where)
        return {"ok": True}

    @app.post("/api/gate")
    def gate(body: GateIn):
        if runtime.gates.pending is None:
            return _error(409, "no_gate")
        answer = body.model_dump(exclude_none=True)
        pending = runtime.gates.pending or {}
        if not runtime.gates.answer(body.gate_id, answer):
            return _error(409, "no_gate")
        label = answer_label(pending, answer)
        if label:
            runtime.bus.emit("user", text=label)
        return {"ok": True}

    @app.get("/api/gate/back")
    def gate_back(target: str, change: str = ""):
        text = runtime.gates.back_text(target, change)
        if text is None:
            return _error(409, "no_back", target=target)
        return {"ok": True, "text": text}

    # ---- commands ------------------------------------------------------------------------------------
    @app.get("/api/cost")
    def cost():
        session = runtime.session

        def rows(key):
            return [{"name": name, "calls": t.calls, "total_tokens": t.total_tokens,
                     "prompt_tokens": t.prompt_tokens, "completion_tokens": t.completion_tokens,
                     "cost": round(t.cost, 6)} for name, t in session.totals_by(key).items()]

        return {"total": runtime.totals(), "by_node": rows("node"), "by_model": rows("model")}

    @app.get("/api/summary")
    def summary():
        from agent.summary import build_summary

        session = runtime.session
        if not session.history and not session.files and not session.usage:
            return _error(404, "summary_empty")
        name = f"summary-{datetime.now():%Y-%m-%d-%H%M}.txt"
        try:
            state = runtime.graph.get_state({"configurable": {"thread_id": session.thread_id}}).values or None
        except Exception:  # noqa: BLE001 - no checkpoint yet
            state = None
        return Response(build_summary(session, state).encode("utf-8"), media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/mcp")
    def mcp_list():
        mcp = runtime.mcp
        try:
            mcp.ensure_all()
        except Exception as e:  # noqa: BLE001 - the list still shows which server failed
            from agent.errors import report_error

            report_error(e, node="mcp")
        servers = []
        for name, state in mcp.states.items():
            tools = [{"name": t, "description": msg_or_none(f"commands.mcp.tool_descriptions.{t}") or ""}
                     for t in state.tools]
            servers.append({"name": name, "connected": state.connected, "error": bool(state.error),
                            "needs_auth": mcp.needs_auth(name), "auth_set": name in mcp.credentials, "tools": tools})
        return {"servers": servers}

    @app.post("/api/mcp/auth")
    def mcp_auth(body: AuthIn):
        mcp = runtime.mcp
        if body.name not in mcp.specs:
            return _error(404, "unknown_server", name=body.name)
        if not body.secret.strip():
            return _error(400, "empty_text")
        try:
            mcp.set_credentials(body.name, body.secret.strip())
        except Exception as e:  # noqa: BLE001
            from agent.errors import report_error

            return JSONResponse({"ok": False, "error": "mcp", "message": report_error(e, node=body.name)},
                                status_code=500)
        return {"ok": True, "message": msg("commands.mcp.auth_saved", name=body.name),
                "needs_auth": mcp.needs_auth(body.name)}

    @app.get("/api/help")
    def help_text():
        return {"markdown": msg("desktop.help"),
                "cli_markdown": msg("help.text", extensions=", ".join(SUPPORTED_EXTENSIONS))}

    @app.get("/api/model")
    def model_get():
        return {
            "profile": llm.active_profile(),
            "profiles": [{"name": p, "explain": msg_or_none(f"commands.model.explain.{p}")
                          or msg("commands.model.explain_other", profile=p)} for p in llm.profiles()],
            "roles": [{"role": r, "label": msg(f"commands.model.roles.{r}"), "models": llm.load_models(r)}
                      for r in llm.ROLES],
        }

    @app.post("/api/model")
    def model_set(body: ModelIn):
        wanted = body.profile.strip().lower()
        if wanted not in llm.profiles():
            return _error(400, "unknown_profile", profile=wanted)
        if wanted != llm.active_profile():
            llm.set_profile(wanted)
            runtime.bus.emit("line", style="success", text=msg("commands.model.switched", profile=wanted))
        runtime.bus.emit("profile", profile=wanted)
        return {"ok": True, "profile": wanted}

    @app.get("/api/settings")
    def settings_get():
        from agent.api import settings

        return {"key_set": bool(os.getenv(settings.KEY_ENV)), "key_hint": settings.key_hint(),
                "file": str(settings.settings_file())}

    @app.post("/api/settings")
    def settings_set(body: SettingsIn):
        from agent.api import settings
        from agent.config import is_valid_key

        key = body.openrouter_api_key.strip()
        if not key or not is_valid_key(key):
            return _error(400, "bad_key")
        try:
            settings.save_key(key)
        except OSError as e:
            return _error(500, "settings_failed", error=str(e))
        return {"ok": True, "key_hint": settings.key_hint()}

    # ---- files for the iframe ------------------------------------------------------------------------
    app.mount("/api/preview", StaticFiles(directory=str(data_dir() / "preview"), html=True, check_dir=False),
              name="preview")
    app.mount("/api/output", StaticFiles(directory=str(output_dir()), html=True, check_dir=False), name="output")
    ui = ui_dir()
    if ui is not None:
        app.mount("/", StaticFiles(directory=str(ui), html=True), name="ui")
    app.state.stop = threading.Event()
    return app


def _watch_parent(pid: int, interval: float = 2.0) -> None:
    """Exit when the Tauri process is gone (so a crashed window never leaves the sidecar running)."""
    import time

    def alive() -> bool:
        if sys.platform != "win32":
            try:
                os.kill(pid, 0)
                return True
            except OSError:
                return False
        import ctypes

        synchronize, wait_timeout = 0x00100000, 0x00000102
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return False
        try:
            return kernel32.WaitForSingleObject(handle, 0) == wait_timeout
        finally:
            kernel32.CloseHandle(handle)

    def loop():
        while alive():
            time.sleep(interval)
        os._exit(0)

    threading.Thread(target=loop, name="parent-watch", daemon=True).start()


def build_runtime(fake: bool = False, setattr_fn=setattr) -> Runtime:
    from agent.graph import build_graph
    from agent.mcp_client import MCPManager
    from agent.persistence import ConversationStore, open_checkpointer

    if fake:
        from agent.api import fake_llm

        fake_llm.install(setattr_fn)
    runtime = Runtime(build_graph(open_checkpointer()), MCPManager(), ConversationStore(), fake=fake,
                      echo=lambda text: print(text, flush=True))
    runtime.install(setattr_fn)
    return runtime


def serve(port: int = DEFAULT_PORT, fake: bool = False, debug: bool = False) -> None:
    import uvicorn

    from agent.api import settings
    from agent.config import configure_stdio, load_env
    from agent.errors import setup_logging
    from agent.tracing import setup_tracing

    configure_stdio()
    load_env()
    settings.load_key_into_env()
    setup_logging(debug=debug)
    if not fake:
        setup_tracing()
    parent = os.getenv("LOMDA_PARENT_PID")
    if parent and parent.isdigit():
        _watch_parent(int(parent))
    runtime = build_runtime(fake=fake)
    if not fake:
        from agent.cli import check_models

        try:
            check_models()
        except Exception:  # noqa: BLE001 - the check is optional, as in the CLI
            pass
    app = create_app(runtime)
    print(f"LOMDA_API_READY http://127.0.0.1:{port}", flush=True)
    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", loop="asyncio", http="h11",
                    ws="none", lifespan="off", timeout_graceful_shutdown=2)
    finally:
        app.state.stop.set()
        try:
            runtime.mcp.close()
        except Exception:  # noqa: BLE001
            pass
