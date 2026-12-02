"""Part E: a lesson with no source file. Training: [Y/N] with the search cost, research on the request,
the verified facts with their links at a gate of their own, and on approval the lesson is built from
them as from a file. Fewer than 5 verified facts: thin material, add a file. Compliance: the agent asks
for the organization's document. The web search is fake (no network, no cost)."""

import json
from pathlib import Path

import pytest

import agent.llm as llm
import agent.nodes as nodes
from agent import cli, research
from agent.commands import CommandHandler
from agent.graph import build_graph
from agent.messages import msg
from agent.research import SearchResult
from agent.session import Session
from agent.source_package import PACKAGE_FILE, PACKAGE_SEARCHES, format_package, package_markdown
from tests.conftest import make_result
from tests.test_lesson_flow import FakeModel
from tests.test_navigation import script

REQUEST = "בנה לי לומדה על בטיחות בחורף"


def quote(i: int) -> str:
    return f"Official winter safety rule number {i} says drivers must keep a longer distance."


PAGE = "<html><body><h1>Winter</h1><p>Intro text that is long enough to count.</p>" + "".join(
    f"<p>{quote(i)}</p>" for i in range(1, 9)) + "</body></html>"


class PackageModel(FakeModel):
    def __init__(self, kind="TRAINING"):
        super().__init__()
        self.kind = kind

    def __call__(self, messages, **kwargs):
        system = messages[0].content
        if system.startswith("You decide the type of an e-learning lesson from the owner's request alone"):
            self.kinds.append("package_type")
            return make_result(text=self.kind)
        if system.startswith("You plan web research"):
            self.kinds.append("research_ideas")
            self.prompts.append((system, messages[-1].content))
            return make_result(text=json.dumps({"ideas": [{"idea": "i", "kind": "data", "query": "q"}]}))
        if system.startswith("You check an excerpt"):
            return make_result(text='{"injection": false}')
        return super().__call__(messages, **kwargs)


@pytest.fixture
def world(monkeypatch, tmp_path, fake_mcp):
    import agent.persistence as persistence

    searches: list[str] = []
    state = {"facts": 6}

    def search(messages, model, config=None):
        searches.append(messages[-1]["content"])
        facts = [{"fact": f"web fact {i}", "quote": quote(i), "url": f"https://www.gov.il/he/winter/{i}",
                  "title": f"W{i}", "kind": "data"} for i in range(1, state["facts"] + 1)]
        return SearchResult(json.dumps({"facts": facts}), [], model, 10, 5, 0.007)

    monkeypatch.setattr(research, "openrouter_search", search)
    monkeypatch.setattr(research, "fetch_page", lambda url: PAGE)
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    monkeypatch.setattr(persistence, "data_dir", lambda: tmp_path / "data")
    return searches, state, fake_mcp


def run(monkeypatch, fake_mcp, kind="TRAINING", offer="Y", approve="Y"):
    model = PackageModel(kind)
    monkeypatch.setattr(nodes, "call_llm", model)
    monkeypatch.setattr(llm, "call_llm", model)
    session, graph = Session(), build_graph()
    log: list[str] = []
    inner = script({}, save="Y")

    def ask(prompt: str) -> str:
        log.append(prompt)
        if prompt == msg("gate.package.ask"):
            return offer
        if prompt == msg("package.ask"):
            return approve
        return inner(prompt)

    handler = CommandHandler(session, mcp=fake_mcp, graph=graph)
    cli.run_turn(REQUEST, handler, graph, ask_fn=ask)
    return session, graph, model, log


def test_training_without_a_file_builds_from_the_approved_package(monkeypatch, world, output):
    searches, _, fake_mcp = world
    session, graph, model, log = run(monkeypatch, fake_mcp)
    assert msg("gate.package.ask") in log and msg("package.ask") in log
    assert "0.084" in output() and str(PACKAGE_SEARCHES) in output()  # the cost before searching (12 searches)
    assert "web fact 1" in output() and "https://www.gov.il/he/winter/1" in output()  # the facts and links
    assert [p.name for p in session.files] == [PACKAGE_FILE]  # the package joined like an added file
    text = Path(session.files[0]).read_text(encoding="utf-8")
    assert "web fact 6" in text and "https://www.gov.il/he/winter/6" in text
    state = graph.get_state(cli.graph_config(session)).values
    assert state["lesson"] and state["saved_path"]  # the lesson was built and saved from it
    assert msg("package.building") in output()


def test_thin_material_suggests_a_file(monkeypatch, world, output):
    searches, state, fake_mcp = world
    state["facts"] = 3
    session, graph, model, log = run(monkeypatch, fake_mcp)
    searches_done = graph.get_state(cli.graph_config(session)).values["research"]["searches"]
    assert msg("package.thin", count=3, unverified=0, searches=searches_done, minimum=5) in output()
    assert msg("package.ask") not in log and session.files == []


def test_declined_search_searches_nothing(monkeypatch, world, output):
    searches, _, fake_mcp = world
    session, graph, model, log = run(monkeypatch, fake_mcp, offer="N")
    assert searches == [] and msg("package.declined") in output()


def test_not_approved_builds_nothing(monkeypatch, world, output):
    searches, _, fake_mcp = world
    session, graph, model, log = run(monkeypatch, fake_mcp, approve="N")
    assert session.files == [] and msg("package.not_approved") in output()


def test_compliance_asks_for_the_organizations_document(monkeypatch, world, output):
    searches, _, fake_mcp = world
    session, graph, model, log = run(monkeypatch, fake_mcp, kind="COMPLIANCE")
    assert searches == [] and msg("package.compliance") in output()
    assert msg("gate.package.ask") not in log


def test_package_text():
    facts = [{"id": "W1", "fact": "f", "quote": "q", "url": "https://x.gov.il/a", "title": "T"}]
    assert "https://x.gov.il/a" in package_markdown("r", facts)
    shown = format_package({"request": "r", "facts": facts})
    assert msg("package.gate_item", index=1, fact="f", title="T", url="https://x.gov.il/a") in shown


def test_the_desktop_gates():
    from agent.api.gates import ApiGates, gate_kind, item_markdown, question_text

    offer = {"gate": "package_offer", "confirm": {"kind": "package", "focus": "r", "searches": 4, "cost": 0.028}}
    assert ApiGates.resolve(offer, {"action": "yes"}) == {"confirmed": True}
    assert item_markdown(offer) == msg("package.offer", focus="r", searches=4, cost=0.028)
    gate = {"gate": "package", "request": "r", "facts": [{"id": "W1", "fact": "f", "url": "u", "title": "T"}]}
    assert gate_kind(gate) == "yesno" and ApiGates.resolve(gate, {"action": "yes"}) == {"confirm": True}
    assert question_text(gate) == msg("package.ask").replace(" [Y/N]: ", "").strip()


class VariedModel(PackageModel):
    """A new idea every round (the agent asks again with the queries already searched)."""

    def __call__(self, messages, **kwargs):
        system = messages[0].content
        if system.startswith("You plan web research"):
            self.kinds.append("research_ideas")
            n = self.kinds.count("research_ideas")
            self.prompts.append((system, messages[-1].content))
            return make_result(text=json.dumps({"ideas": [{"idea": f"i{n}{k}", "kind": "guidance",
                                                           "query": f"q{n}{k}"} for k in range(4)]}))
        return super().__call__(messages, **kwargs)


def test_no_file_uses_the_whole_search_cap_in_varied_rounds(monkeypatch, world):
    """2.12: 3 searches and the material was called thin. Now rounds of other aspects (Hebrew and English)
    run until enough usable facts come or all 12 searches are used."""
    from agent.source_package import package_research

    searches, state, _ = world
    state["facts"] = 0  # nothing usable: every search of the cap is tried
    model = VariedModel()
    monkeypatch.setattr(nodes, "call_llm", model)
    update = package_research({"question": REQUEST, "package": {"type": "training", "confirmed": True}}, {})
    assert len(searches) == PACKAGE_SEARCHES == update["package"]["searches"]
    first = model.prompts[0][0]  # the system prompt of the first round
    assert "English" in first and "OSHA" in first and "Israel Institute for Occupational Safety" in first
    assert "Already searched" in model.prompts_of("research_ideas")[1]
    assert update["answer"].startswith(msg("package.thin", count=0, unverified=0, searches=12, minimum=5))


def test_unverified_facts_from_official_sources_are_kept_and_marked(monkeypatch, world, output):
    """A blocked official page: the fact is shown as unverified ("mark only when sure"), not dropped; only
    a rejected source is dropped, and the thin answer lists it with its site and reason."""
    from agent.source_package import gate_package, package_research

    searches, state, _ = world

    def search(messages, model, config=None):
        facts = [{"fact": f"blocked {i}", "quote": quote(i), "url": f"https://www.gov.il/blocked/{i}",
                  "kind": "guidance"} for i in range(1, 6)]
        facts.append({"fact": "shop", "quote": quote(9), "url": "https://ladders-shop.co.il/a", "kind": "guidance"})
        return SearchResult(json.dumps({"facts": facts}), [], model, 10, 5, 0.007)

    def blocked(url):
        raise research.FetchError("HTTP 403")

    monkeypatch.setattr(research, "openrouter_search", search)
    monkeypatch.setattr(research, "fetch_page", blocked)
    monkeypatch.setattr(research, "render_page", blocked)
    monkeypatch.setattr(nodes, "call_llm", PackageModel())
    update = package_research({"question": REQUEST, "package": {"type": "training", "confirmed": True}}, {})
    package = update["package"]
    assert len(package["unverified"]) == 5 and package["facts"] == []
    assert "answer" not in update  # 5 unverified from gov.il are enough for the gate
    rejected = [f for f in update["web_facts"] if f["status"] == "rejected"]
    assert [f["site"] for f in rejected] == ["ladders-shop.co.il"]

    import agent.source_package as sp

    requests = []

    def answer(request):
        requests.append(request)
        return {"confirm": True, "accepted_facts": [package["unverified"][0]["id"]]}

    monkeypatch.setattr(sp, "interrupt", answer)
    done = gate_package({"question": REQUEST, "package": package}, {"configurable": {"thread_id": "t1"}})
    shown = format_package(requests[0])
    assert msg("package.unverified_title") in shown and "blocked 1" in shown
    text = Path(done["source_package_file"]).read_text(encoding="utf-8")
    assert "blocked 1" in text and msg("package.file_unverified") in text and "blocked 2" not in text


def test_the_thin_answer_lists_every_rejected_source():
    from agent.source_package import not_used_lines

    facts = [{"status": "rejected", "site": "nevo-copy.example", "url": "https://nevo-copy.example/x",
              "reason": "nevo-copy.example: not an official, academic or recognised safety/health source"},
             {"status": "unverified", "site": "gov.il", "url": "https://www.gov.il/y", "reason": "page not loaded: HTTP 403"}]
    lines = "\n".join(not_used_lines(facts))
    assert "nevo-copy.example" in lines and "https://www.gov.il/y" in lines and "not an official" not in lines


def test_the_desktop_package_gate_takes_the_marked_facts():
    from agent.api.gates import ApiGates

    gate = {"gate": "package", "request": "r", "facts": [], "unverified": [{"id": "W2", "fact": "f", "url": "u"}]}
    reply = ApiGates.resolve(gate, {"action": "approve", "accepted_facts": ["W2", "W9"]})
    assert reply == {"confirm": True, "accepted_facts": ["W2"]}
