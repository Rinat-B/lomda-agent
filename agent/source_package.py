"""A lesson with no source file: a "source package" of verified web facts (training only).

The owner asks for a lesson and adds no file. Training: the agent offers a web search ([Y/N] with the
search cost), researches the request, and shows the verified facts with their links at a gate of their
own. On approval the facts are written to a Markdown file (data/packages/<thread>/web_sources.md) that
joins the conversation like a file added with /add, and the lesson is built from it as from any other
file (agent.cli.finish_package). Fewer than PACKAGE_MIN_FACTS verified facts: the material is thin and
the agent suggests adding a file. Compliance: the agent asks for the organization's own document,
since compliance lessons are built only from it.

    scope_check (build, no files) -> package_type -> package_offer -> package_research -> gate_package -> END
"""

from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from agent.messages import msg

PACKAGE_SEARCHES = 4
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
    """Research the request itself (several ideas, no gap round); keep the verified facts."""
    from agent.nodes import research
    from agent.research import VERIFIED, research_config

    wide = {**research_config(), "gap_ideas": 0, "max_searches": PACKAGE_SEARCHES}
    found = research({**state, "research_focus": None, "research_wide": False, "package_research": wide}, config)
    facts = [f for f in found.get("web_facts") or [] if f["status"] == VERIFIED]
    package = {**(state.get("package") or {}), "facts": facts, "searches": found["research"]["searches"]}
    update = {"package": package, "web_facts": found.get("web_facts"), "research": found.get("research")}
    if len(facts) < PACKAGE_MIN_FACTS:
        update["answer"] = msg("package.thin", count=len(facts), minimum=PACKAGE_MIN_FACTS)
    return update


def route_after_package_research(state: dict) -> str:
    return "gate_package" if len((state.get("package") or {}).get("facts") or []) >= PACKAGE_MIN_FACTS else "end"


def package_markdown(request: str, facts: list[dict]) -> str:
    """The package as a source file: each fact with its quote and link."""
    lines = [msg("package.file_title", request=request), ""]
    for i, f in enumerate(facts, 1):
        lines += [f"## {i}. {f['fact']}", "", f"> \"{f.get('quote', '')}\"", "",
                  msg("package.file_source", title=f.get("title") or f.get("site") or f["url"], url=f["url"]), ""]
    return "\n".join(lines)


def gate_package(state: dict, config: RunnableConfig) -> dict:
    """The verified facts with their links; Y writes them as the lesson's source file."""
    from agent.nodes import _configurable
    from agent.persistence import data_dir

    package = state.get("package") or {}
    facts = package.get("facts") or []
    reply = interrupt({"gate": "package", "request": state["question"],
                       "facts": [{"id": f["id"], "fact": f["fact"], "url": f["url"], "title": f.get("title", "")}
                                 for f in facts]})
    if not (isinstance(reply, dict) and reply.get("confirm")):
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
    return "\n".join(lines)


def is_package_file(path: str | Path) -> bool:
    return Path(path).name == PACKAGE_FILE
