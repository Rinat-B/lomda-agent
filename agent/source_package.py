"""A lesson with no source file: a "source package" of verified web facts (training only).

The owner asks for a lesson and adds no file. Training: the agent offers a web search ([Y/N] with the
search cost), researches the request, and shows the verified facts with their links at a gate of their
own. On approval the facts are written to a Markdown file (data/packages/<thread>/web_sources.md) that
joins the conversation like a file added with /add, and the lesson is built from it as from any other
file (agent.cli.finish_package).

The search uses the whole cap (PACKAGE_SEARCHES, 12) in rounds of different aspects, in Hebrew and in
English, before it calls the material thin (2.12: three searches and six rejected sources ended a run on
ladder safety). A fact from an acceptable source whose quote could not be checked (a blocked page) is not
dropped: the gate shows it as unverified, to mark only when sure (as at gate 2). Only a rejected source is
dropped, and every rejected one is listed with its site and reason. Fewer than PACKAGE_MIN_FACTS verified
and unverified facts: the material is thin and the agent suggests adding a file. Compliance: the agent asks for the organization's own document,
since compliance lessons are built only from it.

    scope_check (build, no files) -> package_type -> package_offer -> package_research -> gate_package -> END
"""

import re
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from agent.messages import msg

PACKAGE_SEARCHES = 12
PACKAGE_IDEAS = 4  # ideas per round, one search each: different aspects first
PACKAGE_MIN_FACTS = 5
PACKAGE_FILE = "web_sources.md"

PACKAGE_TYPE_PROMPT = """You decide the type of an e-learning lesson from the owner's request alone (no source file was given).
COMPLIANCE: the organization's own rules, procedures, policies or regulations that its employees must follow.
TRAINING: knowledge or skills on a subject in general.
Answer with exactly one word: TRAINING or COMPLIANCE."""


def package_type(state: dict, config: RunnableConfig) -> dict:
    from agent.nodes import _call

    result = _call("source_package", [SystemMessage(PACKAGE_TYPE_PROMPT), HumanMessage(state["question"])],
                   config, role="small")
    if "COMPLIANCE" in result.text.upper():
        return {"package": {"type": "compliance"}, "answer": msg("package.compliance")}
    return {"package": {"type": "training"}}


def route_after_package_type(state: dict) -> str:
    return "package_offer" if (state.get("package") or {}).get("type") == "training" else "end"


def search_cost() -> float:
    from agent.research import research_config

    return round(PACKAGE_SEARCHES * research_config().get("search_cost_usd", 0.007), 3)


def package_offer(state: dict, config: RunnableConfig) -> dict:
    """[Y/N] before any paid search: what will be searched, how many searches, about how much."""
    reply = interrupt({"gate": "package_offer", "confirm": {"kind": "package", "focus": state["question"],
                                                            "searches": PACKAGE_SEARCHES, "cost": search_cost()}})
    if isinstance(reply, dict) and reply.get("confirmed"):
        return {"package": {**(state.get("package") or {}), "confirmed": True}}
    return {"package": {**(state.get("package") or {}), "confirmed": False}, "answer": msg("package.declined")}


def route_after_package_offer(state: dict) -> str:
    return "package_research" if (state.get("package") or {}).get("confirmed") else "end"


def package_research(state: dict, config: RunnableConfig) -> dict:
    """Research the request itself in rounds of different aspects (no gap round), up to the search cap;
    keep the verified facts and the unverified ones from acceptable sources."""
    from agent.nodes import research
    from agent.research import UNVERIFIED, VERIFIED, research_config

    wide = {**research_config(), "gap_ideas": 0, "max_searches": PACKAGE_SEARCHES, "open_ideas": PACKAGE_IDEAS,
            "searches_per_idea": 1, "diverse": True, "target_facts": 2 * PACKAGE_MIN_FACTS}
    found = research({**state, "research_focus": None, "research_wide": False, "package_research": wide}, config)
    all_facts = found.get("web_facts") or []
    israeli_first = lambda f: bool(f.get("foreign"))  # noqa: E731 - Israeli sources take precedence
    facts = sorted((f for f in all_facts if f["status"] == VERIFIED), key=israeli_first)
    unverified = sorted((f for f in all_facts if f["status"] == UNVERIFIED), key=israeli_first)
    package = {**(state.get("package") or {}), "facts": facts, "unverified": unverified,
               "searches": found["research"]["searches"],
               "uncovered": uncovered_aspects((found.get("research") or {}).get("ideas") or [], facts + unverified)}
    update = {"package": package, "web_facts": all_facts, "research": found.get("research")}
    if len(facts) + len(unverified) < PACKAGE_MIN_FACTS:
        update["answer"] = "\n".join([msg("package.thin", count=len(facts), unverified=len(unverified),
                                           searches=package["searches"], minimum=PACKAGE_MIN_FACTS)]
                                     + not_used_lines(all_facts))
    return update


def uncovered_aspects(ideas: list[dict], usable: list[dict]) -> list[str]:
    """The searched aspects that no usable fact came from (finding 17a: say what the research did not cover)."""
    covered = {f.get("idea") for f in usable}
    return list(dict.fromkeys(str(i.get("query") or i.get("idea")) for i in ideas
                              if i.get("idea") not in covered and (i.get("query") or i.get("idea"))))


def foreign_mark(fact: dict) -> str:
    """" (foreign jurisdiction: hse.gov.uk)" for a source outside Israel (finding 17c), else ""."""
    return " " + msg("package.foreign", site=fact.get("site") or "") if fact.get("foreign") else ""


def not_used_lines(facts: list[dict]) -> list[str]:
    """Every fact that did not make it, with its site and why (rejected first): for the thin answer."""
    from agent.display_he import note_he
    from agent.research import REJECTED, UNVERIFIED

    lines = []
    for status, key in ((REJECTED, "package.rejected_item"), (UNVERIFIED, "package.unverified_item")):
        for f in facts:
            if f["status"] == status:
                lines.append(msg(key, site=f.get("site") or f["url"], reason=note_he(f.get("reason", "")), url=f["url"]))
    return ([""] + [msg("package.not_used_title")] + lines) if lines else []


def route_after_package_research(state: dict) -> str:
    package = state.get("package") or {}
    usable = len(package.get("facts") or []) + len(package.get("unverified") or [])
    return "gate_package" if usable >= PACKAGE_MIN_FACTS else "end"


def package_markdown(request: str, facts: list[dict]) -> str:
    """The package as a source file: each fact with its quote and link (an unverified one the owner
    marked says so)."""
    from agent.research import UNVERIFIED

    lines = [msg("package.file_title", request=request), ""]
    for i, f in enumerate(facts, 1):
        mark = (" " + msg("package.file_unverified") if f.get("status") == UNVERIFIED else "") + foreign_mark(f)
        lines += [f"## {i}. {f['fact']}{mark}", "", f"> \"{f.get('quote', '')}\"", "",
                  msg("package.file_source", title=f.get("title") or f.get("site") or f["url"], url=f["url"]), ""]
    return "\n".join(lines)


def gate_package(state: dict, config: RunnableConfig) -> dict:
    """The verified facts with their links; Y writes them as the lesson's source file."""
    from agent.nodes import _configurable
    from agent.persistence import data_dir

    from agent.display_he import note_he

    package = state.get("package") or {}
    facts = package.get("facts") or []
    unverified = package.get("unverified") or []
    reply = interrupt({"gate": "package", "request": state["question"],
                       "facts": [{"id": f["id"], "fact": f["fact"] + foreign_mark(f), "url": f["url"],
                                  "title": f.get("title", "")} for f in facts],
                       "uncovered": package.get("uncovered") or [],
                       "unverified": [{"id": f["id"], "fact": f["fact"] + foreign_mark(f), "url": f["url"], "site": f.get("site", ""),
                                       "reason": note_he(f.get("reason", ""))} for f in unverified]})
    if not (isinstance(reply, dict) and reply.get("confirm")):
        return {"answer": msg("package.not_approved")}
    marked = set(reply.get("accepted_facts") or [])
    facts = facts + [f for f in unverified if f["id"] in marked]
    if not facts:
        return {"answer": msg("package.not_approved")}
    thread = str(_configurable(config).get("thread_id") or "conversation")[:8]
    folder = data_dir() / "packages" / thread
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / PACKAGE_FILE
    path.write_text(package_markdown(state["question"], facts), encoding="utf-8")
    return {"source_package_file": str(path), "answer": msg("package.approved", count=len(facts))}


def format_package(request: dict) -> str:
    """The gate's item: the request and the numbered facts with their links (CLI and desktop)."""
    lines = [msg("package.gate_title", count=len(request.get("facts") or []), request=request.get("request", ""))]
    for i, f in enumerate(request.get("facts") or [], 1):
        lines.append(msg("package.gate_item", index=i, fact=f["fact"], title=f.get("title") or f["url"], url=f["url"]))
    if request.get("unverified"):
        lines += ["", msg("package.unverified_title")]
        lines += [msg("package.gate_unverified", index=i, fact=f["fact"], site=f.get("site") or f["url"],
                      reason=f.get("reason") or "-", url=f["url"])
                  for i, f in enumerate(request["unverified"], 1)]
    if request.get("uncovered"):
        lines += ["", msg("package.uncovered", items="; ".join(request["uncovered"]))]
    return "\n".join(lines)


def is_package_file(path: str | Path) -> bool:
    return Path(path).name == PACKAGE_FILE


_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")


def web_locators(chunks: list[dict]) -> list[dict]:
    """The package file's chunks named by their web source (finding 16): each fact's paragraphs (its
    "## N." heading, quote and link) get the site, the link and the page title in their locator, so the
    gates, the lesson and the report say "osh.org.il" and not "web_sources.md, paragraph 7"."""
    from agent.research import domain_of

    groups: list[list[dict]] = []
    for chunk in chunks:
        if chunk.get("kind") == "heading" and chunk["text"].startswith("## "):
            groups.append([])
        if groups:
            groups[-1].append(chunk)
    out = {id(c): c for c in chunks}
    for group in groups:
        link = next((m for c in group for m in [_LINK.search(c["text"])] if m), None)
        if link is None:
            continue
        title, url = link.group(1).strip(), link.group(2)
        site = domain_of(url) or url
        for c in group:
            out[id(c)] = {**c, "locator": {"file": site, "url": url, "title": title or site,
                                           "paragraph": c["locator"].get("paragraph", 1)}}
    return [out[id(c)] for c in chunks]
