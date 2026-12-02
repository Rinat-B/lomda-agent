"""report.md for the content owner: coverage, review rounds, open and fixed findings,
sources per screen, models, cost. All the Hebrew text comes from messages_he.json."""

import re
from datetime import date

from agent.evaluation import COVERAGE_THRESHOLD, MAX_FIX_ROUNDS, coverage_summary
from agent.display_he import note_he
from agent.messages import msg, msg_or_none

REPORT_FILE = "report.md"


def _category(name: str) -> str:
    try:
        return msg(f"report.category.{name}")
    except KeyError:
        return name


def _one_line(text: str) -> str:
    return " ".join(str(text or "").split())


_BLOCK = re.compile(r"block (\d+)(?: \(([a-z_]+)\))?")
_ALTERNATE = re.compile(r",?\s*alternate\b")
_MAIN = re.compile(r",\s*main\b")
# labels of the checker prompts ("[screen 2, block 1, paragraph]") that models copy into quotes
_PROMPT_LABEL = re.compile(r"\[screen \d+, block \d+, [a-z_]+\]\s*(?:alternate question \(shown on retry\)|question)?:?\s*")


def where_text(where: str) -> str:
    """ "block 5 (multiple_choice), alternate" in the reader's language."""
    def block(m: re.Match) -> str:
        kind = m.group(2)
        name = msg_or_none(f"report.block_types.{kind}") if kind else None
        return msg("report.block", number=m.group(1), type=name or kind or "-")

    if (where or "").startswith("illustration "):  # the illustration logic checker
        return msg("report.where_illustration", file=where.removeprefix("illustration ").strip())
    text = _MAIN.sub("", where or "")
    text = _ALTERNATE.sub(", " + msg("report.alternate"), text)
    return _BLOCK.sub(block, text).strip(" ,") or "-"


def quote_text(evidence: str) -> str:
    return _one_line(_PROMPT_LABEL.sub("", evidence or ""))


def check_label(label: str) -> str:
    """ "single_answer 1, 2, 3" -> the check's Hebrew name and its screens."""
    name, _, screens = label.partition(" ")
    hebrew = msg_or_none(f"report.checks.{name}") or name
    return msg("report.check_screens", check=hebrew, screens=screens) if screens else hebrew


def _finding_lines(f: dict) -> list[str]:
    category = _category(f["category"])
    if f.get("screen"):
        lines = [msg("report.item", screen=f["screen"], where=where_text(f.get("where", "")), category=category,
                     problem=_one_line(f.get("problem")))]
    else:
        lines = [msg("report.item_lesson", category=category, problem=_one_line(f.get("problem")))]
    if quote_text(f.get("evidence", "")):
        lines.append(msg("report.quote", text=quote_text(f["evidence"])[:300]))
    if f.get("suggestion"):
        lines.append(msg("report.suggestion", text=_one_line(f["suggestion"])))
    return lines


def illustration_lines(state: dict) -> list[str]:
    """Every planned illustration: built, static or removed, and its browser check."""
    notes = state.get("illustration_notes") or {}
    if not notes:
        return [msg("report.illustrations_none")]
    lines = []
    for file, n in sorted(notes.items(), key=lambda kv: (kv[1].get("screen") or 0)):
        status = msg_or_none(f"report.illustration_status.{n.get('status')}") or n.get("status", "")
        check = msg_or_none(f"report.illustration_check.{n.get('check')}") or ""
        lines.append(msg("report.illustration_item", screen=n.get("screen") or "-", title=n.get("title") or file,
                         status=status, check=check))
        for reason in ([n["reason"]] if n.get("reason") and n.get("status") != "built" else []) + (n.get("problems") or [])[:3]:
            lines.append(msg("report.illustration_reason", reason=_one_line(note_he(reason))[:200]))
    return lines


def web_lines(state: dict, lesson: dict) -> list[str]:
    """The research summary and the web sources the lesson cites, apart from the owner's files."""
    from agent.research import REJECTED, UNVERIFIED, VERIFIED

    facts = state.get("web_facts") or []
    research = state.get("research") or {}
    if not facts and not research:
        return [msg("report.web_none")]
    lines = [msg("report.web_summary", searches=research.get("searches", 0),
                 verified=sum(f["status"] == VERIFIED for f in facts),
                 unverified=sum(f["status"] == UNVERIFIED for f in facts),
                 rejected=sum(f["status"] == REJECTED for f in facts))]
    cited = {loc["url"]: loc for s in lesson["screens"] for b in s["blocks"] for loc in b.get("sources", [])
             if loc.get("url")}
    accepted = set(state.get("accepted_facts") or [])
    if cited:
        lines += ["", msg("report.web_used_title")]
        lines += [msg("report.web_used", site=loc["file"], title=loc.get("title") or loc["file"], url=url)
                  for url, loc in cited.items()]
    else:
        lines.append(msg("report.web_unused"))
    lines += [msg("report.web_accepted", site=f["site"], fact=_one_line(f["fact"]), url=f["url"])
              for f in facts if f["id"] in accepted]
    # every source that did not make it, with its site and why (finding 14: six rejected, no reasons shown)
    for status, title, key in ((REJECTED, "report.web_rejected_title", "report.web_rejected"),
                               (UNVERIFIED, "report.web_unverified_title", "report.web_unverified")):
        left = [f for f in facts if f["status"] == status and f["id"] not in accepted]
        if left:
            lines += ["", msg(title)]
            lines += [msg(key, site=f.get("site") or f["url"], reason=note_he(f.get("reason", "")), url=f["url"])
                      for f in left]
    return lines


def not_rechecked(state: dict) -> bool:
    """The run ended without checking its last fixes again (the cost cap or the call budget)."""
    return bool(state.get("cost_stop") or (state.get("review") or {}).get("budget_stop"))


# A quoted text this long (letters and digits) that is no longer in the lesson counts as gone; the
# quotes of language findings are short ("את תיק של שכנו"), so this is lower than a proof quote.
MIN_GONE_QUOTE = 6


def maybe_fixed(open_findings: list[dict], lesson: dict) -> list[dict]:
    """Open findings whose quoted text is no longer in the lesson: a fix probably removed it, but no
    checker looked again. Found in code (letters and digits only, so spacing and punctuation do not
    matter); a finding without a usable quote stays open."""
    from agent.evaluation import normalize_quote, screen_text

    text = normalize_quote(lesson.get("title", "") + " " + " ".join(screen_text(s) for s in lesson["screens"]))
    out = []
    for f in open_findings:
        quote = normalize_quote(quote_text(f.get("evidence", "")))
        if len(quote) >= MIN_GONE_QUOTE and quote not in text:
            out.append(f)
    return out


def build_report(state: dict, usage: list, source_label, elapsed_minutes: int | None = None) -> str:
    """The report text. `usage` is a list of UsageRecord; `source_label(locator)` names a source."""
    lesson = state["lesson"]
    findings = state.get("findings") or []
    review = state.get("review") or {}
    open_ = [f for f in findings if f["status"] == "open"]
    fixed = [f for f in findings if f["status"] == "fixed"]
    unverified = maybe_fixed(open_, lesson) if not_rechecked(state) else []
    open_ = [f for f in open_ if not any(f is u for u in unverified)]
    files = list(dict.fromkeys(loc["file"] for s in lesson["screens"] for b in s["blocks"]
                               for loc in b.get("sources", [])))
    lines = [
        msg("report.title", title=lesson["title"]), "",
        msg("report.type", type=msg(f"lesson_types.{lesson['lesson_type']}")),
        msg("report.date", date=date.today().strftime("%d.%m.%Y")),
        msg("report.files", files=", ".join(files) or "-"),
        msg("report.screens", count=len(lesson["screens"])), "",
    ]
    stop = state.get("cost_stop")
    if stop:  # said at the top: the owner must know the lesson was not fully checked and fixed
        lines += [msg("report.cost_stop", node=stop["node"], spent=stop["spent"], cap=stop["cap"],
                      open=len(open_)) + (" " + msg("report.cost_stop_maybe", count=len(unverified)) if unverified else ""), ""]
    cov = coverage_summary(state.get("key_points"), lesson, state.get("coverage_matches"))
    lines += [msg("report.coverage_title"), ""]
    if cov:
        lines.append(msg("report.coverage", taught=cov["taught"], total=cov["total"], percent=cov["percent"]))
        if cov["percent"] < COVERAGE_THRESHOLD:
            lines.append(msg("report.coverage_low", threshold=COVERAGE_THRESHOLD))
        if cov["missing"]:
            lines += ["", msg("report.missing_title")]
            lines += [msg("report.missing_item", point=p) for p in cov["missing"]]
    else:
        lines.append(msg("report.coverage_unknown"))
    lines.append("")

    lines += [msg("report.checks_title"), "",
              msg("report.rounds", rounds=state.get("review_round") or 0, max=MAX_FIX_ROUNDS),
              msg("report.counts", found=len(findings), fixed=len(fixed), open=len(open_))]
    if unverified:
        lines.append(msg("report.counts_maybe", count=len(unverified)))
    if state.get("writer_models"):
        lines.append(msg("report.writers", models=", ".join(dict.fromkeys(state["writer_models"]))))
    checker_models = list(dict.fromkeys(r.model for r in usage if r.node in ("evaluator",)))
    if checker_models:
        lines.append(msg("report.checkers", models=", ".join(checker_models)))
    if review.get("same_family"):
        lines.append(msg("report.same_family", families=", ".join(review["same_family"])))
    if review.get("no_independent"):
        lines.append(msg("report.no_independent", families=", ".join(review["no_independent"])))
    for check, error in (review.get("failed") or {}).items():
        lines.append(msg("report.failed", check=check_label(check)))
    if review.get("fix_failed"):
        lines.append(msg("report.fix_failed", screens=", ".join(str(n) for n in review["fix_failed"])))
    if review.get("budget_stop"):
        lines.append(msg("report.budget_stop", **review["budget_stop"]))
    lines.append("")

    if state.get("suggestions"):  # what the agent proposed, why, and what the owner chose
        lines += [msg("report.suggestions_title"), ""]
        lines += [msg("report.agent_suggestion", text=_one_line(s["text"]), reason=_one_line(s.get("reason")),
                      answer=_one_line(s.get("answer") or "-")) for s in state["suggestions"]]
        lines.append("")
    lines += [msg("report.open_title"), ""]
    if open_:
        for f in sorted(open_, key=lambda f: (f.get("screen") or 0)):
            lines += _finding_lines(f)
    else:
        lines.append(msg("report.no_open"))
    if unverified:  # the quoted text is gone from the lesson, but no checker looked again
        lines += ["", msg("report.maybe_fixed_title"), "", msg("report.maybe_fixed_note"), ""]
        for f in sorted(unverified, key=lambda f: (f.get("screen") or 0)):
            lines += _finding_lines(f)
    lines += ["", msg("report.fixed_title"), ""]
    if fixed:
        for f in sorted(fixed, key=lambda f: (f.get("screen") or 0)):
            if f.get("fixed_round") == "code" and f.get("screen"):  # set in code (colon_list_intros)
                lines.append(msg("report.fixed_item_code", screen=f["screen"], category=_category(f["category"]),
                                 problem=_one_line(f.get("problem"))))
            elif f.get("screen"):
                lines.append(msg("report.fixed_item", screen=f["screen"], category=_category(f["category"]),
                                 round=f.get("fixed_round") or "-", problem=_one_line(f.get("problem"))))
            else:  # a finding on the whole lesson (no screen)
                lines.append(msg("report.fixed_item_lesson", category=_category(f["category"]),
                                 round=f.get("fixed_round") or "-", problem=_one_line(f.get("problem"))))
    else:
        lines.append(msg("report.no_fixed"))

    lines += ["", msg("report.sources_title"), ""]
    for s in lesson["screens"]:
        locs = [loc for b in s["blocks"] for loc in b.get("sources", [])]
        labels = ", ".join(dict.fromkeys(source_label(loc).strip("()") for loc in locs)) or "-"
        lines.append(msg("report.source_item", number=int(s["id"][1:]), title=s["title"], sources=labels))

    lines += ["", msg("report.web_title"), ""] + web_lines(state, lesson)
    lines += ["", msg("report.illustrations_title"), ""] + illustration_lines(state)

    calls = len(usage)
    tokens = sum(r.prompt_tokens + r.completion_tokens for r in usage)
    cost = sum(r.cost for r in usage)
    lines += ["", msg("report.cost_title"), "", msg("report.cost", calls=calls, tokens=f"{tokens:,}", cost=cost)]
    by_node: dict[str, list] = {}
    for r in usage:
        by_node.setdefault(r.node, []).append(r)
    for node, records in by_node.items():
        lines.append(msg("report.cost_node", node=msg_or_none(f"report.nodes.{node}") or node, calls=len(records),
                         cost=sum(r.cost for r in records)))
    if elapsed_minutes is not None:
        lines += ["", msg("report.elapsed", minutes=elapsed_minutes)]
    return "\n".join(lines).rstrip() + "\n"
