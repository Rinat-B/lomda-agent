"""The desktop app's runtime: one conversation, one worker thread, the CLI's own run path.

The worker runs agent.cli.run_turn / run_graph exactly as the CLI loop does. Three CLI functions
are replaced while the API runs (no change to their modules):
  - agent.console.show   -> every printed line becomes an event (node, line, markdown, error, cost_line)
  - agent.cli.ask_gate   -> ApiGates.ask_gate: a gate event, then wait for the UI's answer
  - agent.cli.open_preview -> a lesson_saved event with a URL the UI opens in an iframe
"""

import re
import threading
import uuid
from pathlib import Path
from typing import Callable

from rich.markdown import Markdown
from rich.text import Text

from agent.api.events import EventBus
from agent.api.gates import ApiGates
from agent.messages import msg
from agent.session import Session

NODE_PREFIX = "[INFO] Entering Node: "
_NODE_LINE = re.compile(r"^\[INFO\] Entering Node: (?P<name>\S+)(?: \((?P<detail>[^)]*)\))?(?: — (?P<he>.*))?$")
STYLE_KINDS = {"yellow": "warning", "green": "success", "dim": "muted", "bold": "plain"}
UPLOADS = "uploads"


class Busy(Exception):
    """A run is going on (and no gate waits for an answer)."""


def _safe_name(name: str) -> str:
    base = Path(name or "").name.strip()
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", base)
    return base or "file"


class Runtime:
    def __init__(self, graph, mcp, store, fake: bool = False, echo: Callable[[str], None] | None = None):
        from agent.commands import CommandHandler

        self.graph = graph
        self.mcp = mcp
        self.store = store
        self.fake = fake
        self.echo = echo
        self.bus = EventBus()
        self.bus.listener = self._record
        self.gates = ApiGates(self)
        self.session = Session()
        self._wrap_usage(self.session)
        self.handler = CommandHandler(self.session, mcp=mcp, store=store, graph=graph,
                                      ask_line=self._no_input, ask_secret=self._no_input)
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()

    # ---- patches -------------------------------------------------------------------------------
    def install(self, setattr_fn: Callable = setattr) -> None:
        """Route the CLI's output, gates and preview to this runtime (monkeypatch.setattr in tests)."""
        import agent.cli as cli
        import agent.console as console
        from agent.gates import set_command_hook

        setattr_fn(console, "show", self.show)
        setattr_fn(cli, "ask_gate", self.gates.ask_gate)
        setattr_fn(cli, "open_preview", self.lesson_saved)
        handle_busy = cli.handle_busy

        def api_handle_busy(busy, session, graph, ask_fn=None, store=None, sleep=None):
            """Free models busy: the CLI's own handling, with its 1/2/3 and [Y/N] asked in a modal."""
            return handle_busy(busy, session, graph, ask_fn=self.gates.ask_prompt, store=store, sleep=sleep,
                               stopped_key="desktop.ui.busy_stopped")

        def api_answer_first(first, ask_fn=None):
            """A chat message to a conversation that stands at a gate: the gate's first answer."""
            self.gates.preload({"action": "text", "text": first})
            return self._no_input

        setattr_fn(cli, "handle_busy", api_handle_busy)
        setattr_fn(cli, "answer_first", api_answer_first)
        set_command_hook(None)  # gate commands come as their own requests

    @staticmethod
    def _no_input(_prompt: str) -> str:
        """Commands that ask [Y/N] in the terminal get their answer from the UI's own request."""
        raise EOFError

    def _wrap_usage(self, session: Session) -> None:
        record = session.record_usage

        def record_and_emit(node, result):
            record(node, result)
            self.bus.emit("cost", totals=self.totals())

        session.record_usage = record_and_emit  # graph_config() and the guard read it from the session

    # ---- output ----------------------------------------------------------------------------------
    def show(self, renderable, style: str | None = None, base_dir: str | None = None) -> None:
        """agent.console.show in serve mode: one event per printed item."""
        if isinstance(renderable, Markdown):
            text = renderable.markup
            self.bus.emit("markdown", text=text)
        else:
            text = renderable.plain if isinstance(renderable, Text) else str(renderable)
            self.emit_line(text, style, path=base_dir == "L")
        if self.echo is not None:
            try:
                self.echo(text)
            except Exception:  # noqa: BLE001 - the echo is for the developer only
                pass

    def emit_line(self, text: str, style: str | None = None, path: bool = False) -> None:
        stripped = text.strip()
        node = _NODE_LINE.match(stripped)
        if node:
            he = node.group("he")  # the Hebrew name and detail (agent.nodes.node_line); never the English
            self.bus.emit("node", name=node.group("name"), detail=None if he else node.group("detail"),
                          label=he or self._node_label(node.group("name")))
            return
        if stripped.startswith("[ERROR]"):
            self.bus.emit("error", text=stripped)
            return
        if stripped.startswith("[INFO]"):  # a status line that is not a node (research counts, model switch)
            self.bus.emit("info", text=stripped[len("[INFO]"):].strip())
            return
        if stripped.startswith("[COST]"):
            self.bus.emit("cost_line", text=stripped, totals=self.totals())
            return
        kind = "path" if path else STYLE_KINDS.get((style or "").split(" ")[0], "plain")
        self.bus.emit("line", text=text, style=kind)

    @staticmethod
    def _node_label(name: str) -> str:
        """The node's Hebrew name (report.nodes, else desktop.nodes), else its code name."""
        from agent.nodes import node_label

        return node_label(name)

    # ---- state -----------------------------------------------------------------------------------
    def busy(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def totals(self) -> dict:
        t = self.session.totals(self.session.usage)
        return {"calls": t.calls, "prompt_tokens": t.prompt_tokens, "completion_tokens": t.completion_tokens,
                "total_tokens": t.total_tokens, "cost": round(t.cost, 6)}

    def files(self) -> list[dict]:
        out = []
        for path in self.session.files:
            source = self.session.sources.get(path)
            out.append({
                "name": path.name,
                "kind": path.suffix.lstrip(".").upper(),
                "size": path.stat().st_size if path.exists() else None,
                "units": source.units if source else None,
                "unit_label": msg(f"commands.read.units.{source.unit_type}") if source else None,
                "chunks": len(source.chunks) if source else None,
            })
        return out

    # ---- runs ------------------------------------------------------------------------------------
    def _start(self, target: Callable[[], object]) -> None:
        with self._lock:
            if self.busy():
                raise Busy
            self.bus.emit("run_started")

            def work():
                from agent.errors import report_error

                try:
                    target()
                except Exception as e:  # noqa: BLE001 - run_graph reports its own errors; this is the rest
                    report_error(e, node="api")
                finally:
                    self.bus.emit("run_finished", totals=self.totals(), files=self.files())

            self._worker = threading.Thread(target=work, name="agent-run", daemon=True)
            self._worker.start()

    def message(self, text: str) -> str:
        """A chat message: the free text of a waiting gate, a gate command, or a new turn.
        Returns "gate", "command" or "run"."""
        from agent.gates import is_gate_command

        text = (text or "").strip()
        if not (self.busy() and self.gates.pending is None):
            self.bus.emit("user", text=text)
        if not self.busy() and self.gates.pending is None:
            thread_id = self.handler.resume_choice(text)  # '/resume N', or a number after the list
            if thread_id:
                self.handler.resume_listed = False
                self.resume(thread_id)
                return "resume"
        if self.gates.pending is not None:
            if is_gate_command(text):
                self.handler.handle(text)
                return "command"
            self.gates.answer(None, {"action": "text", "text": text})
            return "gate"
        from agent.cli import run_turn

        self._start(lambda: run_turn(text, self.handler, self.graph))
        return "run"

    def resume(self, thread_id: str) -> bool:
        from agent.cli import finish_package, run_graph
        from agent.persistence import paused_conversations

        if self.busy():
            raise Busy
        if thread_id not in {p.thread_id for p in paused_conversations(self.graph, self.store)}:
            return False
        if self.session.files:
            self.store.save(self.session)  # keep the current conversation before switching
        from agent.api.transcript import load

        shown = load(thread_id)  # before this resume adds its own lines to it
        self.store.restore(thread_id, self.session)
        self.bus.emit("session_new", thread_id=thread_id)
        self.bus.emit("line", style="success", text=msg("desktop.resumed", files=len(self.session.files),
                                                         chunks=len(self.session.index)))
        self.bus.emit("files", files=self.files())
        self.replay(thread_id, shown)
        self._start(lambda: finish_package(self.handler, self.graph,
                                           run_graph(self.session, self.graph, None, ask_fn=self.gates.ask_prompt,
                                                     store=self.store)))
        return True

    def _record(self, event: dict) -> None:
        from agent.api.transcript import record

        session = getattr(self, "session", None)
        if session is not None:
            record(session.thread_id, event)

    def replay(self, thread_id: str, shown: list[dict] | None = None) -> None:
        """The resumed conversation as it was shown (agent/api/transcript.py): the owner's messages, the
        agent's lines and answers, progress, the gate cards (closed) and costs, in order; then the gate asks
        again. Without a transcript: the requests, gate cards and answers from the checkpoints."""
        from agent.api.gates import history_gate_event
        from agent.api.transcript import load, record
        from agent.replay import checkpoint_events, gate_label, seed_history

        events = checkpoint_events(self.graph, thread_id)
        seed_history(self.session, events)
        shown = load(thread_id) if shown is None else shown
        if shown or events:
            self.bus.emit("info", text=msg("history.title"), history=True)
        if shown:
            for n, e in enumerate(shown, 1):
                data = {k: v for k, v in e.items() if k != "type"}
                if e["type"] == "gate":
                    data["gate"] = {**data["gate"], "id": -n, "preview_url": None}
                self.bus.emit(e["type"], **data, history=True)
            return
        rebuilt = []
        for n, e in enumerate(events, 1):
            if e["role"] == "gate":
                rebuilt.append(("gate", {"gate": history_gate_event(e["request"], -n)}))
            elif e["role"] == "user":
                rebuilt.append(("user", {"text": e["text"], "gate": gate_label(e.get("gate", ""))}))
            else:
                rebuilt.append(("markdown", {"text": e["text"]}))
        for type_, data in rebuilt:
            self.bus.emit(type_, **data, history=True)
            record(thread_id, {"type": type_, **data})  # the next resume shows it too, before what follows

    def new(self, wait: float = 30.0) -> None:
        """A new conversation. A gate that waits is paused first (it stays in /resume)."""
        if self.gates.pending is not None:
            self.gates.answer(None, {"action": "pause"})
        worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(wait)
        if self.busy():
            raise Busy
        self.handler.new()
        self.bus.emit("session_new", thread_id=self.session.thread_id)
        self.bus.emit("files", files=self.files())
        self.bus.emit("cost", totals=self.totals())

    def wait_idle(self, timeout: float | None = None) -> bool:
        worker = self._worker
        if worker is not None:
            worker.join(timeout)
        return not self.busy()

    # ---- files -----------------------------------------------------------------------------------
    def add_upload(self, filename: str, content: bytes) -> bool:
        """Save an uploaded file under data/uploads and add it like /add (MCP read, injection_guard)."""
        from agent.persistence import data_dir

        if self.busy() and self.gates.pending is None:
            raise Busy
        folder = data_dir() / UPLOADS / uuid.uuid4().hex[:8]
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / _safe_name(filename)
        path.write_bytes(content)
        added = self.handler.add(str(path))
        self.bus.emit("files", files=self.files())
        return added

    # ---- previews --------------------------------------------------------------------------------
    def export_preview(self, lesson: dict, illustrations: dict | None) -> str | None:
        """Gate 3: the lesson in data/preview (as the CLI's preview), served at /api/preview/."""
        import shutil

        from agent.errors import report_error
        from agent.lesson_export import export_lesson
        from agent.persistence import data_dir

        folder = data_dir() / "preview"
        shutil.rmtree(folder, ignore_errors=True)
        try:
            export_lesson(lesson, folder, placeholders=True, illustrations=illustrations)
        except Exception as e:  # noqa: BLE001 - the card still shows the summary
            report_error(e, node="preview")
            return None
        return f"/api/preview/index.html?v={uuid.uuid4().hex[:6]}"

    def motif_preview(self, candidates: list, palette: dict) -> str | None:
        from agent.motif import preview_html
        from agent.persistence import data_dir

        try:
            path = data_dir() / "preview" / "motifs.html"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(preview_html(candidates, palette), encoding="utf-8")
        except Exception:  # noqa: BLE001 - the text on the card is enough
            return None
        return f"/api/preview/motifs.html?v={uuid.uuid4().hex[:6]}"

    def lesson_saved(self, index_html: str) -> None:
        """agent.cli.open_preview in serve mode: the saved lesson's URL instead of a browser window."""
        from agent.persistence import output_dir

        path = Path(index_html).resolve()
        try:
            rel = path.relative_to(output_dir().resolve()).as_posix()
        except ValueError:
            self.bus.emit("lesson_saved", url=None, path=str(path))
            return
        self.bus.emit("lesson_saved", url=f"/api/output/{rel}", path=str(path))
