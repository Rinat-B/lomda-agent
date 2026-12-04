"""Gates in the desktop app: a LangGraph interrupt becomes a `gate` event (a card or a modal in the
UI), and the worker thread waits for the UI's answer.

ApiGates.ask_gate has the signature of agent.gates.ask_gate and replaces it in agent.cli while the
API runs. It returns the same resume values and raises the same exceptions (GoBack, CostPause,
GateExit), so agent.cli.run_graph handles everything after the answer exactly as in the CLI.
"""

import itertools
import queue
import re
import threading

from agent.gates import (CostPause, GateExit, display_folder, format_motifs, format_review, format_screens_note,
                         format_structure, format_topic_map, format_unverified)
from agent.messages import msg, msg_or_none
from agent.navigation import ALLOWED, GoBack, back_proposal, describe_proposal

REVIEW_GATES = ("topics", "structure", "review")
YESNO_GATES = ("write_files", "save", "browser_check", "cost_cap", "package")
ACTIONS = ("approve", "change", "ask", "back", "yes", "no", "pause", "text", "choice")
FILES_CHOICES = ("1", "2")
BUSY_CHOICES = ("1", "2", "3")


class AskAgain(Exception):
    """The answer does not fit the gate; the gate keeps waiting (the text says why)."""

    def __init__(self, text: str):
        super().__init__(text)
        self.text = text


def gate_kind(request: dict) -> str:
    if request.get("confirm"):
        return "confirm"
    gate = request.get("gate")
    if gate in YESNO_GATES:
        return "yesno"
    if gate in ("type", "clarify"):
        return gate
    return "review"


def _lines(*parts: str) -> str:
    return "\n\n".join(p for p in parts if p)


def item_markdown(request: dict) -> str:
    """What the CLI prints for the gate's item (the card's body)."""
    gate = request.get("gate")
    if request.get("confirm"):
        proposal = request["confirm"]
        if proposal.get("kind") == "package":
            return msg("package.offer", focus=proposal.get("focus", ""), searches=proposal.get("searches", 0),
                       cost=proposal.get("cost", 0))
        if proposal.get("kind") == "research":
            return msg("gate.research.title", focus=proposal.get("focus", ""), searches=proposal.get("searches", 0),
                       cost=proposal.get("cost", 0))
        return describe_proposal(proposal) if proposal.get("kind") == "back" else msg("gate.cancel.title")
    if gate == "type":
        proposed = msg(f"lesson_types.{request['lesson_type']}")
        reason = msg("gate.type.reason", reason=request["reason"]) if request.get("reason") else ""
        return _lines(reason, _plain_question(msg("gate.type.ask", type=proposed)))
    if gate == "clarify":
        defaults = request.get("defaults") or {}
        suggestion = (request.get("suggestion") or {}).get("text", "")
        question = ""
        if request.get("missing"):
            parts = [msg(f"conversation.ask_{m}") for m in request["missing"]]
            question = msg("conversation.question", parts=" ".join(parts), audience=defaults.get("audience", ""),
                           screens=defaults.get("screens", ""))
        return _lines(files_question_text(request), suggestion, question)
    if gate in ("write_files", "save"):
        files = "\n".join(msg('gate.write_files.file', name=f"`{n}`").strip() for n in request.get("files", []))
        exists = msg("gate.write_files.exists") if request.get("exists") else ""
        return _lines(msg("gate.write_files.title"), f"`{display_folder(request['folder'])}`", files, exists)
    if gate == "browser_check":
        files = "\n".join(msg('gate.browser_check.file', name=f"`{n}`").strip() for n in request.get("files", []))
        return _lines(msg("gate.browser_check.title"), files)
    if gate == "package":
        from agent.source_package import format_package

        return format_package(request)
    if gate == "cost_cap":
        return _lines(msg("cost_cap.title", cap=request["cap"]),
                      msg("cost_cap.spent", spent=request["spent"], node=request["node"], estimate=request["estimate"]),
                      msg("cost_cap.rest", rest=request["rest"]),
                      msg("cost_cap.if_no_ready" if request.get("lesson_ready") else "cost_cap.if_no_pause"))
    if gate == "structure":
        return _lines(format_structure(request["structure"]),
                      format_screens_note(request["screens_note"]) if request.get("screens_note") else "",
                      format_unverified(request["unverified"]) if request.get("unverified") else "",
                      format_motifs(request["motifs"]) if request.get("motifs") else "")
    if gate == "review":
        return format_review(request["summary"])
    return format_topic_map(request.get("topic_map") or request.get("topics") or [])


def files_question_text(request: dict) -> str:
    """Clarify gate: files of both lesson types; one lesson from all of them, or separate ones."""
    q = request.get("files_question")
    if not q:
        return ""
    listing = ", ".join(f"{f} ({msg('lesson_types.' + k)})" for f, k in q["files"].items())
    return msg("conversation.files_question", files=listing, separate=", ".join(q["separate"]))


def gate_options(request: dict) -> list[dict]:
    """Choices shown as radio buttons on the card (the clarify gate's files question)."""
    q = request.get("files_question")
    if request.get("gate") != "clarify" or not q:
        return []
    return [{"value": "1", "label": msg("desktop.ui.files_one")},
            {"value": "2", "label": msg("desktop.ui.files_separate", separate=", ".join(q["separate"]))}]


_CLI_HINT = re.compile(r"\s*\[[^\]]*\]\s*:?\s*$|\s*:\s*$")


def _plain_question(prompt: str) -> str:
    """A CLI prompt without its keyboard hint ("[Y/N]: "): the UI has buttons."""
    return _CLI_HINT.sub("", prompt).strip()


def question_text(request: dict) -> str:
    """The CLI's prompt for this gate (shown under the card), without the keyboard hint."""
    return _plain_question(_cli_prompt(request))


def _cli_prompt(request: dict) -> str:
    gate = request.get("gate")
    if request.get("confirm"):
        return msg(f"gate.{request['confirm']['kind']}.ask")
    if gate == "type":
        return msg("gate.type.ask", type=msg(f"lesson_types.{request['lesson_type']}"))
    if gate == "clarify":
        return msg("conversation.ask")
    if gate == "save":
        return msg("gate.write_files.ask")
    if gate == "browser_check":
        return msg("gate.browser_check.ask", count=len(request.get("files", [])))
    if gate == "cost_cap":
        return msg("cost_cap.ask")
    if gate == "package":
        return msg("package.ask")
    return msg(f"gate.{gate}.ask")


def gate_event(request: dict, gate_id: int) -> dict:
    """A gate request as the UI's card (no previews: ApiGates adds them for the gate that waits)."""
    gate_name = request.get("gate") or ""
    kind = gate_kind(request)
    return {
        "id": gate_id,
        "gate": gate_name,
        "kind": kind,
        "title": msg(f"desktop.gate.titles.{'confirm' if kind == 'confirm' else gate_name}")
        if gate_name or kind == "confirm" else "",
        "markdown": _lines(f"**{request['change_note']}**" if request.get("change_note") else "",
                           item_markdown(request)),
        "change_note": request.get("change_note") or "",
        "answer": request.get("answer") or "",
        "question": question_text(request),
        "back_targets": list(ALLOWED.get(gate_name, ())) if kind == "review" else [],
        "unverified": request.get("unverified") or [],
        "motifs": [{"description": m.get("description", ""), "icons": m.get("icons") or []}
                   for m in request.get("motifs") or []],
        "lesson_ready": bool(request.get("lesson_ready")),
        "preview_url": None,
        "options": gate_options(request),
        "default_option": "2" if gate_options(request) else None,
    }


def history_gate_event(request: dict, gate_id: int) -> dict:
    """A gate of a resumed conversation, shown closed in its place (agent/api/runtime.replay)."""
    try:
        return gate_event(request if isinstance(request, dict) else {}, gate_id)
    except Exception:  # noqa: BLE001 - an old request without a field the card needs: its title only
        gate_name = request.get("gate", "") if isinstance(request, dict) else ""
        return {"id": gate_id, "gate": gate_name, "kind": "review",
                "title": msg_or_none(f"desktop.gate.titles.{gate_name}") or "", "markdown": "",
                "change_note": "", "answer": "", "question": "", "back_targets": [], "unverified": [],
                "motifs": [], "lesson_ready": False, "preview_url": None, "options": [], "default_option": None}


def answer_label(event: dict, answer: dict) -> str:
    """The owner's answer as a chat bubble: free text as typed, a button as a short Hebrew line."""
    text = (answer.get("text") or "").strip()
    if text:
        return text
    action = answer.get("action")
    if action == "back":
        target = answer.get("target") or ""
        return msg("desktop.you.back", target=msg_or_none(f"gate.names.{target}") or target)
    if action == "choice":
        value = str(answer.get("choice") or "")
        label = next((o["label"] for o in event.get("options") or [] if o.get("value") == value), value)
        return msg("desktop.you.choice", label=label)
    if action in ("approve", "yes"):
        return msg("desktop.you.yes" if event.get("kind") in ("yesno", "confirm") else "desktop.you.approved")
    if action in ("no", "change"):
        return msg("desktop.you.no")
    if action == "pause":
        return msg("desktop.you.pause")
    return ""


class ApiGates:
    """The pending gate and its answer queue. One gate waits at a time (one run at a time)."""

    def __init__(self, runtime):
        self.runtime = runtime
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self.pending: dict | None = None
        self._request: dict | None = None
        self._answers: queue.Queue | None = None
        self._preload: dict | None = None

    def preload(self, answer: dict) -> None:
        """The next gate gets this answer first (a chat message to a conversation that stands at a
        gate from an earlier run: agent.cli.answer_first in the CLI)."""
        with self._lock:
            self._preload = answer

    def _wait(self, event: dict, resolve):
        """Emit the gate event, then hand each answer to resolve() until it returns a value."""
        bus = self.runtime.bus
        answers: queue.Queue = queue.Queue()
        with self._lock:
            self.pending, self._answers = event, answers
            if self._preload is not None:
                answers.put(self._preload)
                self._preload = None
        bus.emit("gate", gate=event)
        try:
            while True:
                answer = answers.get()
                try:
                    return resolve(answer)
                except AskAgain as again:
                    bus.emit("line", text=again.text, style="warning", gate_id=event["id"])
        finally:
            with self._lock:
                self.pending, self._request, self._answers = None, None, None
            bus.emit("gate_closed", gate_id=event["id"])

    def ask_prompt(self, prompt: str) -> str:
        """A question the CLI asks outside a gate (agent.cli.handle_busy: 1/2/3, and the [Y/N] of
        /model balanced it may lead to), as a modal. Returns what the CLI user would type."""
        busy = prompt == msg("busy.ask")
        event = {**self._empty_event(), "gate": "busy" if busy else "prompt",
                 "kind": "choice" if busy else "yesno",
                 "title": msg("desktop.gate.titles.busy" if busy else "desktop.gate.titles.confirm"),
                 "markdown": _plain_question(prompt) if not busy else msg("desktop.ui.busy_text"),
                 "question": ""}  # the markdown is the question itself; not twice
        if busy:
            event["options"] = [{"value": v, "label": msg(f"desktop.ui.busy_options.{v}")} for v in BUSY_CHOICES]

        def resolve(answer: dict) -> str:
            action = answer.get("action")
            if busy:
                if action == "pause":
                    return "3"
                value = str(answer.get("choice") or answer.get("text") or "").strip()
                if value in BUSY_CHOICES:
                    return value
                raise AskAgain(msg("desktop.ui.busy_again"))
            if action in ("yes", "approve"):
                return "Y"
            if action in ("no", "change", "pause"):
                return "N"
            raise AskAgain(msg("desktop.errors.yes_or_no"))

        return self._wait(event, resolve)

    def _empty_event(self) -> dict:
        return {"id": next(self._ids), "gate": "", "kind": "", "title": "", "markdown": "", "change_note": "", "answer": "",
                "question": "", "back_targets": [], "unverified": [], "motifs": [], "lesson_ready": False,
                "preview_url": None, "options": [], "default_option": None}

    # ---- the worker side ------------------------------------------------------------------------
    def ask_gate(self, request: dict, *_args, **_kwargs) -> dict:
        self._request = request
        return self._wait(self._gate_event(request), lambda answer: self.resolve(request, answer))

    def _gate_event(self, request: dict) -> dict:
        event = gate_event(request, next(self._ids))
        if event["kind"] == "review" and event["gate"] == "review" and request.get("lesson"):
            event["preview_url"] = self.runtime.export_preview(request["lesson"], request.get("illustrations"))
        if event["kind"] == "review" and event["gate"] == "structure" and request.get("motifs"):
            event["preview_url"] = self.runtime.motif_preview(request["motifs"], request.get("palette") or {})
        return event

    # ---- the request side ---------------------------------------------------------------------
    def answer(self, gate_id: int | None, answer: dict) -> bool:
        """Hand the UI's answer to the waiting gate. False if no gate (or another gate) waits."""
        with self._lock:
            if self.pending is None or self._answers is None:
                return False
            if gate_id is not None and gate_id != self.pending["id"]:
                return False
            self._answers.put(answer)
            return True

    def back_text(self, target: str, change: str = "") -> str | None:
        """The proposal the UI confirms before going back (what runs again, about how many calls)."""
        with self._lock:
            pending = self.pending
        if pending is None or target not in pending["back_targets"]:
            return None
        session = self.runtime.session
        return describe_proposal(back_proposal(target, change, session.usage[session.run_start:]))

    # ---- mapping an answer to a resume value -----------------------------------------------------
    @staticmethod
    def resolve(request: dict, answer: dict) -> dict:
        action = answer.get("action")
        text = (answer.get("text") or "").strip()
        if action not in ACTIONS:
            raise AskAgain(msg("desktop.errors.bad_action"))
        if action == "pause":
            raise GateExit
        kind = gate_kind(request)
        gate = request.get("gate")
        if action == "text":  # a chat message while the gate waits: the gate's free text
            if kind in ("yesno", "confirm"):
                raise AskAgain(msg("desktop.errors.yes_or_no"))
            if not text:
                raise AskAgain(msg("desktop.errors.empty_text"))
            if kind == "clarify" and request.get("files_question"):
                return {"text": text, "files_choice": "2"}
            return {"text": text}
        if kind == "confirm":
            if action not in ("yes", "approve", "no", "change"):
                raise AskAgain(msg("desktop.errors.yes_or_no"))
            if action in ("no", "change"):
                return {"declined": True}
            proposal = request["confirm"]
            if proposal.get("kind") == "back":
                raise GoBack(proposal["target"], proposal.get("change") or "")
            if proposal.get("kind") in ("research", "package"):
                return {"confirmed": True}
            return {"cancelled": True}
        if kind == "yesno":
            if action not in ("yes", "approve", "no", "change"):
                raise AskAgain(msg("desktop.errors.yes_or_no"))
            yes = action in ("yes", "approve")
            if gate == "cost_cap" and not yes and not request.get("lesson_ready"):
                raise CostPause
            reply = {"confirm": yes}
            if yes and request.get("unverified"):  # the source package: unverified facts the owner marked
                known = {f["id"] for f in request["unverified"]}
                reply["accepted_facts"] = [f for f in answer.get("accepted_facts") or [] if f in known]
            return reply
        if kind == "type":
            if action in ("approve", "yes") and text:  # typed text with the button: the classifier reads it
                return {"text": text}
            if action in ("approve", "yes"):
                return {"confirm": True}
            if action in ("change", "no") and not text:
                return {"confirm": False}
            if text:
                return {"text": text}
            raise AskAgain(msg("desktop.errors.empty_text"))
        if kind == "clarify":
            extra: dict = {}
            if request.get("files_question"):
                choice = str(answer.get("choice") or "")
                extra["files_choice"] = choice if choice in FILES_CHOICES else "2"
            if action in ("approve", "yes", "choice") and not text:
                return {"accept": True, **extra}
            if text:
                return {"text": text, **extra}
            raise AskAgain(msg("desktop.errors.empty_text"))
        # the review gates: topics, structure, review
        if action in ("approve", "yes"):
            # typed text with the approve button is free text: the classifier decides (question, change,
            # approve), never a silent approval; the card's choices go with it for an approval
            reply: dict = {"text": text} if text else {"approved": True, "feedback": ""}
            if request.get("unverified") and not request.get("answer"):
                known = {f["id"] for f in request["unverified"]}
                reply["accepted_facts"] = [f for f in answer.get("accepted_facts") or [] if f in known]
            if request.get("motifs"):
                choice = answer.get("motif_choice")
                ok = isinstance(choice, int) and 0 <= choice < len(request["motifs"])
                reply["motif_choice"] = choice if ok else 0
            return reply
        if action in ("change", "no"):
            if not text:
                raise AskAgain(msg(f"gate.{gate}.ask_feedback").strip())
            from agent.console import say

            say(msg(f"gate.{gate}.revising"))
            return {"approved": False, "feedback": text}
        if action == "ask":
            if not text:
                raise AskAgain(msg("desktop.errors.empty_text"))
            return {"text": text}
        if action == "back":
            target = answer.get("target")
            if target not in ALLOWED.get(gate, ()):
                raise AskAgain(msg("gate.back.none"))
            raise GoBack(target, text)
        raise AskAgain(msg("desktop.errors.bad_action"))

