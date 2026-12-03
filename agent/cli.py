"""Interactive CLI: read a line, run a command or send it through the agent graph."""

import argparse
from pathlib import Path
from typing import Callable

from langgraph.types import Command

from agent.commands import CommandHandler
from agent.config import configure_stdio, ensure_openrouter_key, load_env
from agent.console import ask, log, say, say_path, show_markdown
from agent.errors import ModelsBusyError, report_error, setup_logging
from agent.gates import CostPause, GateExit, ask_gate, set_command_hook
from agent.navigation import GoBack
from agent.mcp_client import MCPManager, run_server
from agent._version import __version__
from agent.messages import msg
from agent.session import Session
from agent.tracing import flush_traces, setup_tracing


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="agent", description="E-learning lesson agent")
    parser.add_argument("--debug", action="store_true", help="show full tracebacks on screen")
    parser.add_argument("--mcp", metavar="SERVER", help="run a built-in MCP server over stdio (internal)")
    parser.add_argument("--check-browser", action="store_true",
                        help="check that the illustration browser test can run (installed Edge)")
    # Desktop app (docs/desktop_plan.md): the same exe serves a local HTTP API instead of the prompt.
    parser.add_argument("--serve", action="store_true", help="run the local API for the desktop app")
    parser.add_argument("--port", type=int, default=8765, help="port for --serve (default 8765)")
    parser.add_argument("--fake-llm", action="store_true", help="with --serve: the test fake model, no paid calls")
    parser.add_argument("--version", action="version", version=msg("cli.version", version=__version__))
    return parser.parse_args(argv)


# Every run starts from a clean state: the checkpointer keeps a thread's previous values.
FRESH_RUN = {
    "intent": None,
    "answer": None,
    "sources": [],
    "lesson_type": None,
    "topic_map": None,
    "structure": None,
    "feedback": None,
    "approved": None,
    "gate_answer": None,
    "written_screens": None,
    "written_groups": None,
    "lesson_title": None,
    "lesson_summary": None,
    "lesson": None,
    "output_folder": None,
    "saved_path": None,
    "lesson_started": None,
    "writer_models": None,
    "findings": None,
    "review_round": None,
    "fixed_screens": None,
    "owner_request": None,
    "review": None,
    "report_path": None,
    "key_points": None,
    "web_facts": None,
    "research": None,
    "accepted_facts": None,
    "illustrations": None,
    "illustration_notes": None,
    "requirements": None,
    "audience_in_source": None,
    "reasons": None,
    "screens_note": None,
    "pending": None,
    "research_focus": None,
    "focus_facts": None,
    "change_note": None,
    "package": None,
    "package_research": None,
    "source_package_file": None,
    "clarified": None,
    "suggestions": None,
    "research_wide": None,
    "coverage_matches": None,
    "previous_lesson": None,
    "edit_of": None,
    "context_reasons": None,
    "file_kinds": None,
    "source_files": None,
    "cost_cap": None,
    "cost_stop": None,
    "fixed_illustrations": None,
    "motif_candidates": None,
    "motif": None,
}


def open_preview(index_html: str) -> None:
    """Open the exported lesson in the default browser."""
    import webbrowser
    from pathlib import Path

    webbrowser.open(Path(index_html).resolve().as_uri())


def preview_lesson(lesson: dict, illustrations: dict | None = None) -> None:
    """Gate 3: export the lesson to data/preview (built illustrations, else placeholders) and open it."""
    import shutil

    from agent.lesson_export import export_lesson
    from agent.persistence import data_dir

    folder = data_dir() / "preview"
    shutil.rmtree(folder, ignore_errors=True)
    open_preview(str(export_lesson(lesson, folder, placeholders=True, illustrations=illustrations)))


def preview_motifs(candidates: list, palette: dict) -> None:
    """Gate 2: the motif candidates side by side in the browser (data/preview/motifs.html)."""
    from agent.motif import preview_html
    from agent.persistence import data_dir

    try:
        path = data_dir() / "preview" / "motifs.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(preview_html(candidates, palette), encoding="utf-8")
        open_preview(str(path))
    except Exception:  # noqa: BLE001 - the text at the gate is enough
        pass


def graph_config(session: Session) -> dict:
    return {
        "configurable": {
            "thread_id": session.thread_id,
            "usage_recorder": session.record_usage,
            "usage_records": lambda: list(session.usage[session.run_start:]),
            "index": session.index,
        }
    }


def stream_until_pause(graph, payload, config: dict, resumed_node: str | None = None) -> None:
    """Run the graph and print "[INFO] Entering Node: <name>" when each node starts.

    On resume, LangGraph runs the paused node again from the top; that re-entry is the
    first node to start, and it is not printed a second time.
    """
    from agent.keep_awake import keep_awake

    with keep_awake():  # no Windows sleep while nodes run (not while a gate waits for the user)
        _stream(graph, payload, config, resumed_node)


def _stream(graph, payload, config: dict, resumed_node: str | None) -> None:
    skip = resumed_node
    # durability="sync": the checkpoint of each node is written before the next one starts, so a
    # run stopped anywhere (the cost gate, Ctrl+C, a closed window) continues with /resume.
    for task in graph.stream(payload, config, stream_mode="tasks", durability="sync"):
        if "input" not in task:  # a task result, not a task start
            continue
        if skip is not None and task["name"] == skip:
            skip = None
            continue
        skip = None
        from agent.nodes import node_line

        log(node_line(task["name"], task.get("input") or {}))


def run_graph(session: Session, graph, payload, ask_fn: Callable[[str], str] = ask, store=None,
              rerun_confirmed: bool = False) -> bool:
    """Run (payload) or continue (payload=None) the session's conversation, answering gates
    on the way. Errors are reported and never escape. Returns False if the user asked to quit.
    rerun_confirmed: the owner already chose to run the stopped node again (the busy choice 1 or 2)."""
    start = len(session.usage)
    config = graph_config(session)
    keep_running = True
    try:
        if payload is not None:
            stream_until_pause(graph, payload, config)
        else:
            snapshot = graph.get_state(config)
            if snapshot.next and not snapshot.interrupts:  # stopped inside a node: run it again
                if not rerun_confirmed and not confirm_rerun(session, snapshot, ask_fn):
                    return True
                stream_until_pause(graph, None, config)
        while True:
            snapshot = graph.get_state(config)
            if not snapshot.interrupts:
                break
            paused_node = snapshot.next[0] if snapshot.next else None
            request = snapshot.interrupts[0].value if isinstance(snapshot.interrupts[0].value, dict) else {}
            gate = request.get("gate", "")
            if request.get("change_note"):  # what the agent did about the last change (for /summary)
                session.history.append({"kind": "change_note", "gate": gate, "text": request["change_note"]})
            try:
                resume = ask_gate(snapshot.interrupts[0].value, ask_fn, show_markdown, say,
                                  preview=preview_lesson, say_path=say_path, motif_preview=preview_motifs)
            except GoBack as back:  # confirmed: fork the thread at the earlier gate (agent/navigation.py)
                from agent.navigation import go_back

                session.history.append({"kind": "gate_reply", "gate": gate, "decision": "back", "target": back.target,
                                        **({"change": back.change} if back.change else {})})
                say(msg(f"gate.back.going.{back.target}"))
                stream_until_pause(graph, None, go_back(graph, config, back.target, back.change))
                continue
            stream_until_pause(graph, Command(resume=resume), config, resumed_node=paused_node)
            record_gate_reply(session, graph, config, gate, resume)
            if isinstance(resume, dict) and resume.get("cancelled"):
                say(msg("gate.cancel.done"), style="yellow")
                break
    except CostPause:
        say(msg("cost_cap.paused"), style="yellow")
        return True
    except ModelsBusyError as busy:
        mark_stopped(session, graph, config, "busy")
        if handle_busy(busy, session, graph, ask_fn, store):
            return run_graph(session, graph, None, ask_fn, store, rerun_confirmed=True)  # the stopped node again
        return True
    except (GateExit, EOFError):
        say(msg("gate.paused"), style="yellow")
        return False
    except KeyboardInterrupt:
        paused = bool(graph.get_state(config).interrupts)
        say(msg("gate.paused_at_gate" if paused else "cli.cancelled"), style="yellow")
        return True
    except Exception as e:
        report_error(e)
        mark_stopped(session, graph, config, "error")
        return True
    finally:
        if store is not None:
            store.save(session)

    values = graph.get_state(config).values
    if graph.get_state(config).interrupts:
        session.history.append({"kind": "stopped"})
    elif values.get("saved_path"):
        session.history.append({"kind": "lesson", "title": (values.get("lesson") or {}).get("title"),
                                "path": values["saved_path"], "report": values.get("report_path")})
    elif values.get("answer"):
        session.history.append({"kind": "answer", "text": values["answer"]})
    if values.get("approved"):  # the lesson flow reached its end (write_files)
        session.last_run = dict(values)
    if values.get("answer"):
        show_markdown(values["answer"])
    if values.get("saved_path"):
        say_path(values["saved_path"])
        if values.get("report_path"):
            say_path(values["report_path"])
        open_preview(values["saved_path"])
    totals = session.totals(session.usage[start:])
    log(
        msg(
            "cli.cost_line",
            calls=totals.calls,
            prompt_tokens=totals.prompt_tokens,
            completion_tokens=totals.completion_tokens,
            total_tokens=totals.total_tokens,
            cost=totals.cost,
        )
    )
    return keep_running


def run_question(question: str, session: Session, graph, ask_fn: Callable[[str], str] = ask, store=None) -> bool:
    """Run one question through the graph from a fresh state."""
    from agent.nodes import PREVIOUS_LESSON_KEYS

    session.run_start = len(session.usage)
    session.history.append({"kind": "question", "text": question})
    payload = {**FRESH_RUN, "question": question}
    reasons = reasons_text(graph, session)
    if reasons:
        payload["context_reasons"] = reasons
    last = session.last_run
    if last and last.get("saved_path") and last.get("lesson"):  # the next message may edit it
        payload["previous_lesson"] = {k: last.get(k) for k in PREVIOUS_LESSON_KEYS}
    return run_graph(session, graph, payload, ask_fn, store)


def reasons_text(graph, session: Session) -> str:
    """The recorded reasons of this conversation's last lesson run (type, topics, screens, motifs)."""
    try:
        values = graph.get_state(graph_config(session)).values
    except Exception:  # noqa: BLE001 - no checkpoint yet
        return ""
    lines = []
    if (values.get("reasons") or {}).get("type"):
        lines.append(f"Lesson type {values.get('lesson_type')}: {values['reasons']['type']}")
    lines += [f"Topic '{t['name']}': {t['reason']}" for t in values.get("topic_map") or [] if t.get("reason")]
    lines += [f"Screen {s['number']} '{s['title']}': {s['reason']}"
              for s in (values.get("structure") or {}).get("screens", []) if s.get("reason")]
    from agent.nodes import motif_reasons_lines

    lines += motif_reasons_lines(values)
    return "\n".join(lines)


def run_turn(line: str, handler: CommandHandler, graph, ask_fn: Callable[[str], str] | None = None) -> bool:
    """Handle one input line. Returns False when the user asked to quit."""
    asking = {"ask_fn": ask_fn} if ask_fn else {}
    result = handler.handle(line)
    if result.quit:
        return False
    if result.resume:
        return finish_package(handler, graph, run_graph(handler.session, graph, None, store=handler.store, **asking),
                              ask_fn)
    if result.question:
        waiting = open_run(handler.session, graph)
        if waiting == "gate":  # the conversation stands at a gate: this message answers it
            say(msg("cli.to_gate"), style="yellow")
            first = answer_first(result.question, **asking)
            return finish_package(handler, graph, run_graph(handler.session, graph, None, ask_fn=first,
                                                            store=handler.store), ask_fn)
        if waiting == "stopped":  # never overwrite a run that stopped in the middle
            say(msg("cli.unfinished_run"), style="yellow")
            return True
        return finish_package(handler, graph, run_question(result.question, handler.session, graph,
                                                           store=handler.store, **asking), ask_fn)
    return True


def finish_package(handler: CommandHandler, graph, keep_going: bool, ask_fn: Callable[[str], str] | None = None) -> bool:
    """An approved source package (a lesson without a file, agent/source_package.py): its file joins the
    conversation like a file added with /add, and the lesson is built from it with the same request."""
    try:
        values = graph.get_state(graph_config(handler.session)).values
    except Exception:  # noqa: BLE001 - no checkpoint
        return keep_going
    path = values.get("source_package_file")
    if not keep_going or not path or handler.session.has_file(Path(path)):
        return keep_going
    if not handler._add_path(Path(path)):
        return keep_going
    say(msg("package.building"), style="green")
    return run_question(values["question"], handler.session, graph, store=handler.store,
                        **({"ask_fn": ask_fn} if ask_fn else {}))


BUSY_CHOICES = ("1", "2", "3")
STOP_REASONS = ("busy", "cost", "error")


def mark_stopped(session: Session, graph, config: dict, reason: str) -> None:
    """The run stopped inside a node: keep which and why (Session.history), for the resume notice."""
    try:
        snapshot = graph.get_state(config)
    except Exception:  # noqa: BLE001 - nothing to keep
        return
    if snapshot.next and not snapshot.interrupts:
        session.history.append({"kind": "stopped", "node": snapshot.next[0], "reason": reason})


def rerun_cost(node: str, values: dict, session: Session) -> float:
    """About what running the stopped node again costs: its web searches (paid also on the free
    profile), plus on a paid profile what that node's model calls cost in this conversation so far."""
    from agent.llm import active_profile
    from agent.research import research_config

    per_search = float(research_config().get("search_cost_usd", 0.007))
    searches = 0
    if node == "research" and values.get("lesson_type") == "training":
        from agent.nodes import FOCUS_SEARCHES

        if values.get("research_focus"):
            searches = FOCUS_SEARCHES
        elif isinstance(values.get("package_research"), dict):
            searches = int(values["package_research"].get("max_searches") or 0)
        else:
            searches = int(research_config().get("max_searches") or 0)
    elif node == "package_research":
        from agent.source_package import PACKAGE_SEARCHES

        searches = PACKAGE_SEARCHES
    cost = searches * per_search
    if active_profile() != "free":
        cost += sum(r.cost for r in session.usage if r.node == node)
    return round(cost, 3)


def rerun_notice(session: Session, node: str) -> str:
    """What runs again on resume and why: the node the last run stopped in, and the reason kept
    in the history (models busy, the cost cap, an error), else that it did not finish."""
    from agent.nodes import node_label

    stopped = next((h for h in reversed(session.history) if h.get("kind") == "stopped"), None)
    reason = stopped.get("reason") if stopped and stopped.get("node") == node else ""
    reason_text = msg(f"resume.reason.{reason}" if reason in STOP_REASONS else "resume.reason.unfinished")
    return msg("resume.rerun", node=node_label(node), reason=reason_text)


def confirm_rerun(session: Session, snapshot, ask_fn: Callable[[str], str] = ask) -> bool:
    """Before a resume runs a stopped node again: say which and why; [Y/N] with the cost if it costs."""
    node = snapshot.next[0]
    say(rerun_notice(session, node), style="yellow")
    cost = rerun_cost(node, dict(snapshot.values or {}), session)
    if cost <= 0:
        return True
    for _ in range(3):
        try:
            answer = ask_fn(msg("resume.rerun_ask", cost=cost)).strip().upper()
        except EOFError:
            answer = "N"
        if answer in ("Y", "N"):
            break
    else:
        answer = "N"
    if answer == "Y":
        return True
    say(msg("resume.rerun_declined"), style="yellow")
    return False


def handle_busy(busy, session: Session, graph, ask_fn: Callable[[str], str] = ask, store=None,
                sleep: Callable[[float], None] | None = None, stopped_key: str = "busy.stopped") -> bool:
    """All the free models of a role are rate limited: say so in Hebrew and let the owner choose:
    1 wait a few minutes and try again (a progress line), 2 switch to balanced (the cost and [Y/N]),
    3 stop here (the run is saved for /resume). True = run the stopped node again."""
    import time as _time

    from agent.commands import CommandHandler
    from agent.llm import reset_unavailable_models

    sleep = sleep or _time.sleep
    if store is not None:
        store.save(session)
    say(msg("busy.title", role=msg(f"commands.model.roles.{busy.role}"), minutes=max(1, round(busy.seconds / 60))),
        style="yellow")
    for _ in range(3):
        choice = ask_fn(msg("busy.ask")).strip()
        if choice in BUSY_CHOICES:
            break
        say(msg("busy.again"), style="yellow")
    else:
        choice = "3"
    if choice == "1":
        wait = BUSY_WAIT_MINUTES * 60
        for done in range(0, wait, 30):
            log(msg("busy.waiting", done=done // 60, total=BUSY_WAIT_MINUTES))
            sleep(min(30, wait - done))
        reset_unavailable_models()
        return True
    if choice == "2" and CommandHandler(session, ask_line=ask_fn).model("balanced"):
        return True
    say(msg(stopped_key), style="yellow")
    return False


BUSY_WAIT_MINUTES = 3


def record_gate_reply(session: Session, graph, config: dict, gate: str, resume) -> None:
    """The owner's answer at a gate, and the agent's answer to a question, for /summary."""
    from agent.summary import gate_reply_event

    if isinstance(resume, dict) and resume.get("text"):
        values = graph.get_state(config).values
        if values.get("gate_answer"):  # a question (or status): the gate answered and stayed
            session.history.append({"kind": "gate_reply", "gate": gate, "question": resume["text"]})
            session.history.append({"kind": "gate_answer", "gate": gate, "text": values["gate_answer"]})
            return
        if values.get("pending"):  # a proposal the owner confirms next (back, cancel, research)
            return
        session.history.append({"kind": "gate_reply", "gate": gate, "change": resume["text"]})
        return
    event = gate_reply_event(gate, resume)
    if event:
        session.history.append(event)


def open_run(session: Session, graph) -> str | None:
    """"gate" when this conversation waits at a gate, "stopped" when a lesson run stopped inside a
    node (closed, Ctrl+C, an error), else None (a new message may start a new run)."""
    try:
        snapshot = graph.get_state(graph_config(session))
    except Exception:  # noqa: BLE001 - no checkpoint yet
        return None
    if snapshot.interrupts:
        return "gate"
    if snapshot.next and snapshot.values.get("lesson_type"):
        return "stopped"
    return None


def answer_first(first: str, ask_fn: Callable[[str], str] = ask) -> Callable[[str], str]:
    """ask() that gives `first` to the next prompt (the gate the conversation waits at), then asks."""
    pending = [first]

    def answer(prompt: str) -> str:
        return pending.pop() if pending else ask_fn(prompt)

    return answer


def check_models() -> None:
    """Say which model profile is active, and skip configured models OpenRouter does not
    list (checked at most once a day; if the check fails, carry on without it)."""
    from agent.llm import active_profile, check_available_models
    from agent.persistence import data_dir

    log(msg("llm.profile", profile=active_profile()))
    missing = check_available_models(data_dir() / "models_cache.json")
    if missing:
        log(msg("llm.not_listed", models=", ".join(missing)))


def check_browser() -> int:
    """Run the illustration check on a tiny built-in page: 0 when Edge and Playwright work."""
    from agent.illustrations import NoBrowser, check_illustrations

    page = ('<!doctype html><html dir="rtl" lang="he"><body><button id="b">1</button><p id="o">0</p>'
            '<script>document.getElementById("b").onclick=()=>{document.getElementById("o").textContent="1"}</script>'
            '</body></html>')
    try:
        problems = check_illustrations({"check.html": page}, {})["check.html"]
    except NoBrowser as e:
        say(msg("cli.check_browser.unavailable", reason=str(e)), style="yellow")
        return 1
    if problems:
        say(msg("cli.check_browser.failed", problems="; ".join(problems)), style="yellow")
        return 1
    say(msg("cli.check_browser.ok"))
    return 0


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if args.check_browser:
        configure_stdio()
        raise SystemExit(check_browser())
    if args.mcp:
        # MCP server mode: stdout carries the protocol, so nothing else may run or print.
        run_server(args.mcp)
        return
    if args.serve:
        from agent.api.server import serve

        serve(port=args.port, fake=args.fake_llm, debug=args.debug)
        return

    from agent.graph import build_graph  # heavy imports, not needed in MCP server mode
    from agent.persistence import ConversationStore, open_checkpointer

    configure_stdio()
    load_env()
    log_file = setup_logging(debug=args.debug)
    if args.debug:
        log(msg("cli.debug_on", log_file=str(log_file)))

    if not ensure_openrouter_key():
        say(msg("cli.no_key_warning"), style="yellow")

    tracing_enabled = setup_tracing()
    check_models()
    graph = build_graph(open_checkpointer())
    mcp = MCPManager()
    handler = CommandHandler(Session(), mcp=mcp, store=ConversationStore(), graph=graph)
    set_command_hook(handler.handle)  # /cost, /summary, /model, help typed at a gate run there
    say(msg("cli.welcome"))

    while True:
        try:
            print()
            line = ask(msg("cli.question_prompt"), style="bold cyan")
        except (EOFError, KeyboardInterrupt):
            break
        try:
            if not run_turn(line, handler, graph):
                break
        except KeyboardInterrupt:
            say(msg("cli.cancelled"), style="yellow")
        except Exception as e:
            report_error(e, node="cli")

    try:
        mcp.close()
    except Exception as e:
        report_error(e, node="mcp")
    if tracing_enabled:
        try:
            flush_traces()
        except Exception as e:
            report_error(e, node="tracing")
    say(msg("cli.goodbye"))


if __name__ == "__main__":
    main()
