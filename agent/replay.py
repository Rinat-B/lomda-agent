"""A paused conversation's history, read back from its checkpoints for /resume.

Every gate leaves two writes in the checkpoint store: the gate's request (__interrupt__) and the owner's
answer (__resume__). Together with the request text in the state and the agent's answers at the gates
(gate_answer), they give the conversation as it was, also for conversations saved before run_graph kept
its own history (Session.history). /resume shows them before the gate, in the CLI and the desktop app.
"""

from agent.messages import msg, msg_or_none
from agent.summary import gate_reply_event

TEXT_CHARS = 600
INTERRUPT, RESUME = "__interrupt__", "__resume__"  # LangGraph's write channels for a gate


def _short(text: str) -> str:
    text = str(text or "").strip()
    return text[:TEXT_CHARS] + ("..." if len(text) > TEXT_CHARS else "")


def reply_text(resume) -> str:
    """The owner's answer at a gate as one chat line: free text as typed, a decision in a few words."""
    if not isinstance(resume, dict):
        return ""
    if resume.get("text"):
        return _short(resume["text"])
    if resume.get("approved") is False and resume.get("feedback"):
        return _short(resume["feedback"])
    if resume.get("cancelled"):
        return msg("history.cancelled")
    if resume.get("confirmed"):
        return msg("history.research")
    if resume.get("declined") or resume.get("confirm") is False:
        return msg("desktop.you.no")
    if resume.get("approved") is True or resume.get("confirm") is True or resume.get("accept"):
        return msg("desktop.you.approved")
    return ""


def checkpoint_events(graph, thread_id: str) -> list[dict]:
    """The conversation in order: {"role": "user" | "agent", "text", "gate"?}, {"role": "gate", "request"}
    for each gate the owner answered, plus the history events (gate_reply, question, gate_answer) for
    Session.history."""
    config = {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}
    try:
        tuples = list(graph.checkpointer.list(config))
    except Exception:  # noqa: BLE001 - no checkpoints for this thread
        return []
    events: list[dict] = []
    last_question = last_answer = None
    for t in reversed(tuples):  # oldest first (checkpoint ids grow with time)
        values = t.checkpoint.get("channel_values") or {}
        question = values.get("question")
        if question and question != last_question:
            events.append({"role": "user", "text": _short(question), "event": {"kind": "question", "text": question}})
            last_question = question
        answer = values.get("gate_answer")
        if answer and answer != last_answer:
            events.append({"role": "agent", "text": _short(answer), "event": {"kind": "gate_answer", "text": answer}})
        last_answer = answer
        writes = t.pending_writes or []
        requests = [v for _, channel, v in writes if channel == INTERRUPT]
        resumes = [v for _, channel, v in writes if channel == RESUME and isinstance(v, dict)]
        if not requests or not resumes:
            continue
        first = requests[0][0] if isinstance(requests[0], (list, tuple)) and requests[0] else requests[0]
        request = getattr(first, "value", first)
        gate = request.get("gate", "") if isinstance(request, dict) else ""
        if isinstance(request, dict) and gate:  # the card the owner answered (the desktop app shows it closed)
            events.append({"role": "gate", "gate": gate, "request": request})
        text = reply_text(resumes[0])
        if text:
            events.append({"role": "user", "text": text, "gate": gate,
                           "event": gate_reply_event(gate, resumes[0])})
    return events


def gate_label(gate: str) -> str:
    return msg_or_none(f"gate.names.{gate}") or ""


def seed_history(session, events: list[dict]) -> None:
    """A conversation saved before the gate events were kept: its history comes from the checkpoints."""
    if any(h.get("kind") == "gate_reply" for h in session.history):
        return
    known = {(h.get("kind"), h.get("text")) for h in session.history}
    for e in events:
        event = e.get("event")
        if event and (event.get("kind"), event.get("text")) not in known:
            session.history.append(event)
