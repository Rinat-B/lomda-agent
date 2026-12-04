"""Human-in-the-loop gate answers: parse "[Y/N + comment]" replies.

The accepted words (including the Hebrew-keyboard letters on the Y and N keys) live in
agent/assets/messages_he.json under gate.answers, so no Hebrew is kept in this file.
"""

import re
from dataclasses import dataclass
from typing import Callable

from agent.display_he import note_he
from agent.messages import msg, msg_list

_FIRST_WORD = re.compile(r"^\s*([^\s,:;.\-]+)[\s,:;.\-]*(.*)$", re.DOTALL)
EXIT_WORDS = {"/quit", "quit", "exit", "/exit"}


class GateExit(Exception):
    """The user asked to quit while a gate was waiting. The conversation stays paused."""


class CostPause(Exception):
    """N at the cost gate before a whole lesson is written: the run stays paused at the gate
    (its checkpoint is saved) and /resume asks again. The CLI keeps running."""


@dataclass(frozen=True)
class GateDecision:
    approved: bool
    feedback: str = ""
    # True when the reply started with an approve/reject word (Y, N, ...): decided without
    # a model. False for free text, which the gate node classifies with a small model.
    explicit: bool = True


def parse_decision(text: str) -> GateDecision | None:
    """Approve: Y/y/yes and their Hebrew equivalents. Change: N/n/no (+ comment).
    Any other non-empty text is returned as free text (explicit=False) for the model to
    classify; until then it counts as a change request with the whole text as comment.
    Returns None for empty input (ask again)."""
    text = (text or "").strip()
    if not text:
        return None
    approve = {w.lower() for w in msg_list("gate.answers.approve")}
    reject = {w.lower() for w in msg_list("gate.answers.reject")}
    match = _FIRST_WORD.match(text)
    first, rest = (match.group(1), match.group(2).strip()) if match else (text, "")
    if rest and first.lower() in {w.lower() for w in msg_list("gate.answers.words_alone")}:
        # Hebrew "yes"/"no" begin many sentences ("לא משנה, נוותר", "לא בטוחה"): with more text the
        # model reads the whole reply; only Y/N (and their keyboard letters) take a comment directly
        return GateDecision(approved=False, feedback=text, explicit=False)
    if first.lower() in approve:
        return GateDecision(approved=True, feedback=rest)
    if first.lower() in reject:
        return GateDecision(approved=False, feedback=rest)
    return GateDecision(approved=False, feedback=text, explicit=False)


# ---- topics gate (CLI side) -------------------------------------------------------------
def format_topic_map(topics: list[dict]) -> str:
    """The topic map as Hebrew Markdown: topic, objective, sources."""
    from agent.nodes import source_label

    lines = [msg("gate.topics.title", count=len(topics)), ""]
    for i, t in enumerate(topics, 1):
        sources = ", ".join(dict.fromkeys(source_label(loc) for loc in t["sources"]))
        lines += [
            msg("gate.topics.topic", index=i, name=t["name"]),
            "",
            msg("gate.topics.objective", objective=t["objective"]),
            "",
            *([msg("gate.topics.reason", reason=t["reason"]), ""] if t.get("reason") else []),
            msg("gate.topics.sources", sources=sources),
            "",
        ]
    return "\n".join(lines).rstrip()


def format_structure(structure: dict) -> str:
    """The lesson structure as Hebrew Markdown, one block per screen (a list, not a table,
    so the console's Hebrew display stays intact)."""
    from agent.nodes import source_label

    type_label = msg(f"lesson_types.{structure['lesson_type']}")
    lines = [msg("gate.structure.title", type=type_label, count=len(structure["screens"])), ""]
    if structure["lesson_type"] == "compliance":
        from agent.structure import COMPLIANCE_MAX_WORDS

        lines += [msg("gate.structure.word_limit", max_words=COMPLIANCE_MAX_WORDS), ""]
    for s in structure["screens"]:
        lines += [
            msg("gate.structure.screen", number=s["number"], title=s["title"]),
            "",
            msg("gate.structure.topic", topic=s["topic"]),
            "",
            msg("gate.structure.objective", objective=s["objective"]),
            "",
            msg("gate.structure.points"),
            "",
        ]
        for p in s["points"]:
            sources = ", ".join(dict.fromkeys(source_label(loc) for loc in p["sources"]))
            lines.append(msg("gate.structure.point", text=p["text"], sources=sources))
        lines += [
            "",
            msg("gate.structure.question", question=s["question_idea"]),
            "",
            msg("gate.structure.illustration", illustration=s["illustration"] or msg("gate.structure.none")),
            "",
            msg("gate.structure.diagram", value=msg("gate.structure.yes" if s["decision_diagram"] else "gate.structure.no")),
            "",
        ]
    lines += [msg("gate.structure.motifs_title"), ""]
    lines += [msg("gate.structure.motif", index=i, text=m) for i, m in enumerate(structure["motifs"], 1)]
    return "\n".join(lines).rstrip()


# Commands that run directly at any gate (not sent to the classifier); then the gate asks again.
GATE_COMMANDS = ("/cost", "/summary", "/help", "help", "?", "/model", "/files", "/add")
_command_hook: Callable[[str], object] | None = None


def set_command_hook(hook: Callable[[str], object] | None) -> None:
    """The CLI's command handler, so a / command typed at a gate runs there and returns to the gate."""
    global _command_hook
    _command_hook = hook


def is_gate_command(text: str) -> bool:
    first = (text or "").strip().split(" ", 1)[0].lower()
    return first in GATE_COMMANDS


def _read(ask: Callable[[str], str], prompt: str) -> str:
    while True:
        text = ask(prompt)
        if text.strip().lower() in EXIT_WORDS:
            raise GateExit
        if _command_hook is not None and is_gate_command(text):
            _command_hook(text.strip())
            continue  # back to the same gate
        return text


def ask_type_gate(request: dict, ask: Callable[[str], str], say: Callable[..., None]) -> dict:
    """Short [Y/N] gate for the lesson type: Y keeps the proposal, N switches type."""
    proposed = msg(f"lesson_types.{request['lesson_type']}")
    if request.get("confirm"):
        return ask_proposal(request["confirm"], ask, say)
    if request.get("answer"):
        say(request["answer"])
    elif request.get("reason"):
        say(msg("gate.type.reason", reason=request["reason"]))
    while True:
        text = _read(ask, msg("gate.type.ask", type=proposed))
        decision = parse_decision(text)
        if decision is not None and decision.explicit:
            return {"confirm": decision.approved}
        if text.strip():
            return {"text": text.strip()}  # a question, "status", or the other type in words
        say(msg("gate.type.ask_again"), style="yellow")


OPEN_FINDINGS_SHOWN = 8


def format_review(summary: dict) -> str:
    """Gate 3: the lesson's title, review counts, coverage and the open findings."""
    from agent.report import check_label

    lines = [msg("gate.review.title", title=summary["title"]), ""]
    if summary.get("failed_checks"):  # said first and loudly: the owner must not approve unaware
        labels = ", ".join(check_label(c) for c in summary["failed_checks"])
        lines += [msg("gate.review.checks_not_run", count=len(summary["failed_checks"]), checks=labels), ""]
    if summary.get("same_family"):
        lines += [msg("gate.review.less_independent", families=", ".join(summary["same_family"])), ""]
    lines += [
        msg("gate.review.summary", type=msg(f"lesson_types.{summary['lesson_type']}"), screens=summary["screens"],
            rounds=summary["rounds"], found=summary["found"], fixed=summary["fixed"], open=len(summary["open"])),
    ]
    cov = summary.get("coverage")
    if cov:
        lines.append(msg("gate.review.coverage", taught=cov["taught"], total=cov["total"], percent=cov["percent"]))
        for point in cov["missing"][:OPEN_FINDINGS_SHOWN]:
            lines.append(msg("gate.review.missing_item", point=point))
    if summary.get("budget_stop"):
        lines.append(msg("gate.review.budget_stop", **summary["budget_stop"]))
    if summary.get("cost_stop"):
        lines.append(msg("cost_cap.gate_line", **summary["cost_stop"]))
    if summary.get("suggestion"):
        lines += ["", summary["suggestion"]]
    lines += ["", msg("gate.review.open_title"), ""]
    open_ = summary["open"]
    if not open_:
        lines.append(msg("gate.review.no_open"))
    for f in open_[:OPEN_FINDINGS_SHOWN]:
        problem = " ".join(str(f.get("problem") or "").split())
        if f.get("screen"):
            lines.append(msg("gate.review.open_item", screen=f["screen"], problem=problem))
        else:
            lines.append(msg("gate.review.open_lesson_item", problem=problem))
    if len(open_) > OPEN_FINDINGS_SHOWN:
        lines.append(msg("gate.review.open_more", count=len(open_) - OPEN_FINDINGS_SHOWN))
    return "\n".join(lines)


def format_unverified(facts: list[dict]) -> str:
    """Gate 2: web facts without a verified source, numbered, with the warning."""
    lines = [msg("gate.structure.unverified_title"), "", msg("gate.structure.unverified_note"), ""]
    lines += [msg("gate.structure.unverified_item", number=i, fact=f["fact"], reason=note_he(f.get("reason") or "") or "-")
              for i, f in enumerate(facts, 1)]
    return "\n".join(lines)


def ask_accepted_facts(facts: list[dict], ask: Callable[[str], str], say: Callable[..., None]) -> list[str] | str:
    """The unverified facts the owner marks to include: numbers, or Enter for none. Words that are not
    numbers are returned as they are, for the gate's classifier; numbers out of range ask again (three
    times, then none)."""
    for _ in range(3):
        text = _read(ask, msg("gate.structure.unverified_ask")).strip()
        if not text:
            return []
        numbers = [n.strip() for n in re.split(r"[,\s]+", text) if n.strip()]
        if all(n.isdigit() and 1 <= int(n) <= len(facts) for n in numbers):
            return [facts[int(n) - 1]["id"] for n in dict.fromkeys(numbers)]
        if any(n.isdigit() for n in numbers) and all(n.isdigit() for n in numbers):
            say(msg("gate.structure.unverified_again"), style="yellow")
            continue
        return text
    return []


class RunCancelled(Exception):
    """The owner confirmed cancelling at a gate: the run stays paused there for /resume."""


def ask_proposal(proposal: dict, ask: Callable[[str], str], say: Callable[..., None]) -> dict:
    """[Y/N] on what the gate proposed. Going back: Y raises GoBack (the CLI forks the thread).
    Cancelling: Y resumes with {"cancelled": True}; the CLI then stops and says how to continue."""
    from agent.navigation import GoBack, describe_proposal

    kind = proposal["kind"]
    if kind == "package":
        say(msg("package.offer", focus=proposal["focus"], searches=proposal["searches"], cost=proposal["cost"]),
            style="yellow")
    elif kind == "research":
        say(msg("gate.research.title", focus=proposal["focus"], searches=proposal["searches"], cost=proposal["cost"]),
            style="yellow")
    else:
        say(describe_proposal(proposal) if kind == "back" else msg("gate.cancel.title"), style="yellow")
    for _ in range(3):
        decision = parse_decision(_read(ask, msg(f"gate.{kind}.ask")))
        if decision is not None and decision.explicit:
            if not decision.approved:
                return {"declined": True}
            if kind == "back":
                raise GoBack(proposal["target"], proposal.get("change") or "")
            if kind in ("research", "package"):
                return {"confirmed": True}
            return {"cancelled": True}
        say(msg("gate.proposal_again"), style="yellow")
    return {"declined": True}


def format_screens_note(note: dict) -> str:
    """The requested number of screens could not be met as asked: say why and offer an alternative."""
    key = "gate.structure.screens_note_topics" if note.get("why") == "topics" else "gate.structure.screens_note_max"
    return msg(key, requested=note["requested"], used=note["used"], topics=note.get("topics", ""))


def format_motifs(motifs: list[dict]) -> str:
    alone = len(motifs) == 1 and motifs[0].get("alone") == "duplicate"
    lines = [msg("gate.structure.motif_candidates_title_one" if alone else "gate.structure.motif_candidates_title"), ""]
    lines += [msg("gate.structure.motif_candidate", index=i, text=m["description"], icons=", ".join(m.get("icons") or []))
              for i, m in enumerate(motifs, 1)]
    return "\n".join(lines)


def ask_motif_choice(count: int, ask: Callable[[str], str], say: Callable[..., None]) -> int | str:
    """The chosen candidate's index (Enter or Y = the first), or the owner's words when they wrote
    something else ("the motifs are the same", "suggest others"): free text for the gate's classifier,
    never the first candidate by default. A number out of range asks again (three times, then the first)."""
    for _ in range(3):
        text = _read(ask, msg("gate.structure.motif_ask", count=count)).strip()
        decision = parse_decision(text)
        if not text or (decision is not None and decision.explicit and decision.approved and not decision.feedback):
            return 0
        if text.isdigit():
            if 1 <= int(text) <= count:
                return int(text) - 1
            say(msg("gate.structure.motif_again", count=count), style="yellow")
            continue
        return text
    return 0


def ask_review_gate(request: dict, ask: Callable[[str], str], show: Callable[[str], None],
                    say: Callable[..., None], preview: Callable[[dict], None] | None = None,
                    motif_preview: Callable[[list, dict], None] | None = None) -> dict:
    """Show the reviewed item (or the answer to the last question) and read the reply.

    Returns the interrupt resume value: {"approved", "feedback"} for Y/N answers (decided
    here, no model), or {"text"} for free text (classified by the gate node).
    """
    gate = request["gate"]
    if request.get("confirm"):
        return ask_proposal(request["confirm"], ask, say)
    if request.get("change_note"):  # what the last change did (or why nothing changed), before the item
        say(request["change_note"], style="green")
    if request.get("answer"):
        show(request["answer"])  # the item is unchanged; it is already on screen
    elif gate == "structure":
        show(format_structure(request["structure"]))
        if request.get("screens_note"):
            show(format_screens_note(request["screens_note"]))
        if request.get("unverified"):
            show(format_unverified(request["unverified"]))
        if request.get("motifs"):
            show(format_motifs(request["motifs"]))
            if motif_preview is not None:
                motif_preview(request["motifs"], request.get("palette") or {})
    elif gate == "review":
        if preview is not None:
            preview(request["lesson"], request.get("illustrations"))
            say(msg("gate.review.preview"))
        show(format_review(request["summary"]))
    else:  # "topics"; older saved conversations used the key "topics"
        show(format_topic_map(request.get("topic_map") or request.get("topics")))
    while True:
        text = _read(ask, msg(f"gate.{gate}.ask"))
        decision = parse_decision(text)
        if decision is None:
            say(msg(f"gate.{gate}.ask_again"), style="yellow")
            continue
        if not decision.explicit:
            return {"text": text.strip()}
        if decision.approved:
            reply = {"approved": True, "feedback": decision.feedback}
            if request.get("unverified") and not request.get("answer"):
                facts = ask_accepted_facts(request["unverified"], ask, say)
                if isinstance(facts, str):
                    return {"text": facts}
                reply["accepted_facts"] = facts
            if len(request.get("motifs") or []) > 1:
                choice = ask_motif_choice(len(request["motifs"]), ask, say)
                if isinstance(choice, str):  # words, not a number: the classifier reads them
                    return {"text": choice, **({"accepted_facts": reply["accepted_facts"]} if "accepted_facts" in reply else {})}
                reply["motif_choice"] = choice
            return reply
        feedback = decision.feedback
        while not feedback:
            feedback = _read(ask, msg(f"gate.{gate}.ask_feedback")).strip()
        say(msg(f"gate.{gate}.revising"))
        return {"approved": False, "feedback": feedback}


def display_folder(folder: str) -> str:
    """The output folder as the user knows it: relative to the program's folder."""
    from pathlib import Path

    from agent.persistence import output_dir

    path = Path(folder)
    try:
        return str(path.relative_to(output_dir().parent))
    except ValueError:
        return str(path)


def ask_write_files_gate(request: dict, ask: Callable[[str], str], say: Callable[..., None],
                         say_path: Callable[..., None] | None = None) -> dict:
    """[Y/N] before writing the lesson folder: the target, the files, a warning if it exists."""
    path_line = say_path or say
    say(msg("gate.write_files.title"))
    path_line(display_folder(request["folder"]))
    for name in request.get("files", []):
        path_line(msg("gate.write_files.file", name=name))
    if request.get("exists"):
        say(msg("gate.write_files.exists"), style="yellow")
    while True:
        decision = parse_decision(_read(ask, msg("gate.write_files.ask")))
        if decision is not None and decision.explicit:
            return {"confirm": decision.approved}
        say(msg("gate.write_files.ask_again"), style="yellow")


def ask_browser_check_gate(request: dict, ask: Callable[[str], str], say: Callable[..., None],
                           say_path: Callable[..., None] | None = None) -> dict:
    """[Y/N] before running the generated illustrations in the browser (Code-Exec)."""
    path_line = say_path or say
    say(msg("gate.browser_check.title"))
    for name in request.get("files", []):
        path_line(msg("gate.browser_check.file", name=name))
    while True:
        decision = parse_decision(_read(ask, msg("gate.browser_check.ask", count=len(request.get("files", [])))))
        if decision is not None and decision.explicit:
            return {"confirm": decision.approved}
        say(msg("gate.browser_check.ask_again"), style="yellow")


def ask_package_gate(request: dict, ask: Callable[[str], str], say: Callable[..., None]) -> dict:
    """The source package (no file): the verified facts with their links; [Y/N] to build from them."""
    from agent.source_package import format_package

    say(format_package(request))
    while True:
        decision = parse_decision(_read(ask, msg("package.ask")))
        if decision is not None and decision.explicit:
            reply = {"confirm": decision.approved}
            if decision.approved and request.get("unverified"):  # numbers of the unverified to include
                reply["accepted_facts"] = ask_accepted_facts(request["unverified"], ask, say)
            return reply
        say(msg("gate.browser_check.ask_again"), style="yellow")


def ask_cost_gate(request: dict, ask: Callable[[str], str], say: Callable[..., None]) -> dict:
    """[Y/N] before a paid step that would cross the run's MAX_COST_USD: the cost so far and an
    estimate for the rest. Y raises the cap for this run; N finishes in order, or pauses."""
    say(msg("cost_cap.title", cap=request["cap"]), style="yellow")
    say(msg("cost_cap.spent", spent=request["spent"], node=request["node"], estimate=request["estimate"]))
    say(msg("cost_cap.rest", rest=request["rest"]))
    say(msg("cost_cap.if_no_ready" if request.get("lesson_ready") else "cost_cap.if_no_pause"))
    while True:
        decision = parse_decision(_read(ask, msg("cost_cap.ask")))
        if decision is not None and decision.explicit:
            if not decision.approved and not request.get("lesson_ready"):
                raise CostPause
            return {"confirm": decision.approved}
        say(msg("cost_cap.ask_again"), style="yellow")


def ask_clarify_gate(request: dict, ask: Callable[[str], str], say: Callable[..., None]) -> dict:
    """One question at the start: what is missing, with the defaults (Enter or Y accepts them), and the
    agent's suggestion when the material is thin. /add works here too."""
    defaults = request["defaults"]
    files_choice = None
    if request.get("files_question"):
        q = request["files_question"]
        listing = ", ".join(f"{f} ({msg('lesson_types.' + k)})" for f, k in q["files"].items())
        say(msg("conversation.files_question", files=listing, separate=", ".join(q["separate"])), style="yellow")
        for _ in range(3):
            answer = _read(ask, msg("conversation.files_ask")).strip()
            if answer in ("", "1", "2"):
                files_choice = answer or "2"
                break
            say(msg("conversation.files_again"), style="yellow")
        else:
            files_choice = "2"
    if request.get("suggestion"):
        say(request["suggestion"]["text"], style="yellow")
    if not request.get("missing") and not request.get("suggestion"):
        return {"accept": True, "files_choice": files_choice}
    if request.get("missing"):
        parts = [msg(f"conversation.ask_{m}") for m in request["missing"]]
        say(msg("conversation.question", parts=" ".join(parts), audience=defaults["audience"], screens=defaults["screens"]))
    text = _read(ask, msg("conversation.ask")).strip()
    decision = parse_decision(text)
    if not text or (decision is not None and decision.explicit and decision.approved and not decision.feedback):
        return {"accept": True, "files_choice": files_choice}
    return {"text": text, "files_choice": files_choice}


def ask_gate(request: dict, ask: Callable[[str], str], show: Callable[[str], None],
             say: Callable[..., None], preview: Callable[[dict], None] | None = None,
             say_path: Callable[..., None] | None = None, motif_preview: Callable[[list, dict], None] | None = None) -> dict:
    """Answer whichever gate the graph is waiting at."""
    if request.get("gate") == "type":
        return ask_type_gate(request, ask, say)
    if request.get("gate") in ("write_files", "save"):  # "save": conversations paused before day 6
        return ask_write_files_gate(request, ask, say, say_path)
    if request.get("gate") == "browser_check":
        return ask_browser_check_gate(request, ask, say, say_path)
    if request.get("gate") == "cost_cap":
        return ask_cost_gate(request, ask, say)
    if request.get("gate") == "clarify":
        return ask_clarify_gate(request, ask, say)
    if request.get("gate") == "package" and not request.get("confirm"):
        return ask_package_gate(request, ask, say)
    return ask_review_gate(request, ask, show, say, preview, motif_preview)
