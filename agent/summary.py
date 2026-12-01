"""The conversation's summary for the content owner (/summary in the CLI, "create summary" in the desktop
app), in Hebrew:

  1. what the owner asked for and the lesson type;
  2. the topics that were approved;
  3. at every gate: what the owner asked to change and what the agent did;
  4. the owner's questions and short answers;
  5. where the lesson was saved, and the open findings;
  appendix: technical details (cost and use by node and model).

The events come from Session.history, kept with the conversation (so the summary is complete after
/resume): the requests and their outcomes, and the gate events run_graph records ("gate_reply", what the
owner answered; "gate_answer" and "change_note", what the agent said). The lesson type, the topics and
the findings come from the conversation's last state, when there is one.
"""

from datetime import datetime
from pathlib import Path

from agent.messages import msg

ANSWER_CHARS = 300
FINDINGS_SHOWN = 8
GATES = ("type", "clarify", "topics", "structure", "review", "write_files", "browser_check", "cost_cap", "package",
         "package_offer")


def default_path(base: Path) -> Path:
    return base / f"summary-{datetime.now():%Y-%m-%d-%H%M}.txt"


def target_path(arg: str, base: Path) -> Path:
    """The file to write: the given path, a file inside a given folder, or output/summary-<time>.txt."""
    raw = arg.strip().strip('"').strip("'").strip()
    if not raw:
        return default_path(base)
    path = Path(raw).expanduser()
    if path.is_dir() or raw.endswith(("/", "\\")):
        return default_path(path)
    return path if path.suffix else path.with_suffix(".txt")


def _short(text: str, limit: int = ANSWER_CHARS) -> str:
    text = " ".join(str(text or "").split())
    return text[:limit] + ("..." if len(text) > limit else "")


def _gate_name(gate: str) -> str:
    return msg(f"summary.gate.{gate}") if gate in GATES else gate


def build_summary(session, state: dict | None = None) -> str:
    state = state or getattr(session, "last_run", None) or {}
    history = list(session.history)
    lines = [msg("summary.title"), msg("summary.date", date=datetime.now().strftime("%d.%m.%Y %H:%M")), ""]

    # 1. the request and the lesson type
    lines.append(msg("summary.request_title"))
    requests = [h["text"] for h in history if h.get("kind") == "question"]
    lines += [msg("summary.request", text=_short(r)) for r in requests] or [msg("summary.none")]
    if state.get("lesson_type"):
        reason = (state.get("reasons") or {}).get("type")
        lines.append(msg("summary.type", type=msg(f"lesson_types.{state['lesson_type']}"))
                     + (" " + msg("summary.type_reason", reason=_short(reason, 200)) if reason else ""))
    if session.files:
        lines.append(msg("summary.files", files=", ".join(p.name for p in session.files)))

    # 2. the approved topics
    if state.get("topic_map"):
        lines += ["", msg("summary.topics_title")]
        lines += [msg("summary.topic", index=i, name=t["name"]) for i, t in enumerate(state["topic_map"], 1)]

    # 3. the gates: what the owner asked to change, and what the agent did
    gate_lines = []
    questions = []
    for i, h in enumerate(history):
        kind = h.get("kind")
        if kind == "gate_reply" and h.get("change"):
            gate_lines.append(msg("summary.change_asked", gate=_gate_name(h.get("gate", "")), text=_short(h["change"])))
        elif kind == "gate_reply" and h.get("decision") in ("approved", "back", "cancelled", "research"):
            gate_lines.append(msg(f"summary.decision.{h['decision']}", gate=_gate_name(h.get("gate", "")),
                                  target=_gate_name(h.get("target", "")) if h.get("target") else ""))
        elif kind == "change_note":
            gate_lines.append(msg("summary.agent_did", text=_short(h["text"])))
        elif kind == "gate_reply" and h.get("question"):
            answer = next((x["text"] for x in history[i + 1:i + 4] if x.get("kind") == "gate_answer"), "")
            questions.append((h["question"], answer))
    if gate_lines:
        lines += ["", msg("summary.gates_title")] + gate_lines

    # 4. questions and short answers (at the gates, and between runs)
    for i, h in enumerate(history):
        if h.get("kind") == "answer":
            asked = next((x["text"] for x in reversed(history[:i]) if x.get("kind") == "question"), "")
            questions.append((asked, h["text"]))
    if questions:
        lines += ["", msg("summary.questions_title")]
        for q, a in questions:
            lines.append(msg("summary.qa_question", text=_short(q, 200)))
            lines.append(msg("summary.qa_answer", text=_short(a) or "-"))

    # 5. where the lesson was saved, and the open findings
    saved = [h for h in history if h.get("kind") == "lesson"]
    lines += ["", msg("summary.result_title")]
    if saved:
        for h in saved:
            lines.append(msg("summary.lesson", title=h.get("title") or "-", path=h.get("path") or "-"))
            if h.get("report"):
                lines.append(msg("summary.report", path=h["report"]))
    elif any(h.get("kind") == "stopped" for h in history):
        lines.append(msg("summary.stopped"))
    else:
        lines.append(msg("summary.not_saved"))
    open_ = [f for f in state.get("findings") or [] if f.get("status") == "open"]
    if state.get("findings") is not None:
        lines.append(msg("summary.open_count", count=len(open_)))
        for f in open_[:FINDINGS_SHOWN]:
            where = msg("summary.screen", n=f["screen"]) if f.get("screen") else msg("summary.whole_lesson")
            lines.append(msg("summary.open_item", where=where, problem=_short(f.get("problem"), 160)))

    # appendix: technical details
    totals = session.totals(session.usage)
    lines += ["", msg("summary.technical_title"),
              msg("summary.cost_total", calls=totals.calls, tokens=totals.total_tokens, cost=totals.cost)]
    for key in ("node", "model"):
        rows = session.totals_by(key)
        if rows:
            lines.append(msg(f"summary.by_{key}"))
            lines += [msg("summary.cost_item", name=name, calls=t.calls, tokens=t.total_tokens, cost=t.cost)
                      for name, t in rows.items()]
    return "\n".join(lines) + "\n"


def gate_reply_event(gate: str, resume) -> dict | None:
    """What the owner answered at a gate, as a history event (run_graph records it)."""
    if not isinstance(resume, dict):
        return None
    event = {"kind": "gate_reply", "gate": gate}
    if resume.get("text"):
        return {**event, "question": resume["text"]} if str(resume["text"]).strip().endswith("?") else \
            {**event, "change": resume["text"]}
    if resume.get("cancelled"):
        return {**event, "decision": "cancelled"}
    if resume.get("confirmed"):
        return {**event, "decision": "research"}
    if resume.get("approved") is True or resume.get("confirm") is True or resume.get("accept"):
        return {**event, "decision": "approved"}
    if resume.get("approved") is False and resume.get("feedback"):
        return {**event, "change": resume["feedback"]}
    return None
