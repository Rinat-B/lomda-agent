"""The owner asks for material from the web at gate 1 (the 30.11 training run asked three times and the
map came back unchanged, with no word about it). Training: [Y/N] with the search cost, research with the
request as its focus, then the map, and a note saying what changed. Compliance: an explanation and the
suggestion to add a file. After any change at a gate, the agent says what it changed or why nothing did."""

import json
from pathlib import Path

import pytest

import agent.nodes as nodes
from agent import cli, research
from agent.graph import build_graph
from agent.messages import msg
from agent.research import SearchResult
from agent.session import Session, SourceDoc
from tests.conftest import make_result
from tests.test_lesson_flow import FakeModel, deck_chunks, topics_json
from tests.test_navigation import script
from tests.test_research import GOV, PAGE, QUOTE

ASK = "חשוב לי מקורות מהאינטרנט ועובדות מעניינות שאין בקובץ"


class WebModel(FakeModel):
    """Research ideas from the focus; the classifier reads the owner's web request as RESEARCH; the map
    gains a WEB topic when verified web facts are offered to it."""

    def __call__(self, messages, **kwargs):
        system, user = messages[0].content, messages[-1].content
        if system.startswith("You plan web research"):
            self.kinds.append("research_ideas")
            self.prompts.append((system, user))
            return make_result(text=json.dumps({"ideas": [{"idea": "i", "kind": "data", "query": "q"}]}))
        if system.startswith("You check an excerpt"):
            return make_result(text='{"injection": false}')
        if system.startswith("You interpret") and "מקורות מהאינטרנט" in user:
            self.kinds.append("classify")
            self.prompts.append((system, user))
            return make_result(text=json.dumps({"decision": "RESEARCH", "change": "עובדות מעניינות מהרשת"},
                                               ensure_ascii=False))
        if system.startswith("You are an instructional designer planning") and "verified web facts were found" in user:
            self.kinds.append("topic_map")
            self.prompts.append((system, user))
            return make_result(text=topics_json(4, extra_name="WEB TOPIC"))
        return super().__call__(messages, **kwargs)


def setup(monkeypatch, tmp_path, found: bool, lesson_type="training"):
    import agent.persistence as persistence

    searches: list[str] = []

    def search(messages, model, config=None):
        searches.append(messages[-1]["content"])
        if not found or len(searches) == 1:  # the first research (before gate 1) finds nothing
            return SearchResult('{"facts": []}', [], model, 10, 5, 0.007)
        return SearchResult(json.dumps({"facts": [{"fact": "web fact", "quote": QUOTE, "url": GOV, "title": "W",
                                                   "kind": "data"}]}), [], model, 10, 5, 0.007)

    monkeypatch.setattr(research, "openrouter_search", search)
    monkeypatch.setattr(research, "fetch_page", lambda url: PAGE)
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    model = WebModel(lesson_type=lesson_type)
    monkeypatch.setattr(nodes, "call_llm", model)
    session = Session()
    session.add_file(Path("deck.pptx"), SourceDoc("slide", 2, deck_chunks(2)))
    return session, model, searches


def run(session, answers: dict, research_answer="Y"):
    graph = build_graph()
    log: list[str] = []
    inner = script(answers)

    def ask(prompt: str) -> str:
        log.append(prompt)
        if prompt == msg("gate.research.ask"):
            return research_answer
        return inner(prompt)

    cli.run_question("build", session, graph, ask_fn=ask)
    return graph.get_state(cli.graph_config(session)).values, log


def test_training_research_request_asks_searches_and_adds_a_topic(monkeypatch, tmp_path, output):
    session, model, searches = setup(monkeypatch, tmp_path, found=True)
    state, log = run(session, {"topics": [ASK, "Y"]})
    assert msg("gate.research.ask") in log
    assert any(msg("gate.research.title", focus="עובדות מעניינות מהרשת", searches=2, cost=0.014) in line
               for line in output().splitlines()) or "0.014" in output()
    focus_prompt = model.prompts_of("research_ideas")[-1]
    assert "עובדות מעניינות מהרשת" in focus_prompt  # the request is the focus
    assert any(t["name"] == "WEB TOPIC" for t in state["topic_map"])
    assert "web fact" in model.prompts_of("topic_map")[-1]  # the verified fact reached the map
    assert msg("gate.change.added", items="WEB TOPIC") in output()
    assert state["research"]["searches"] >= 2 and len(searches) >= 2


def test_nothing_found_keeps_the_map_and_says_why(monkeypatch, tmp_path, output):
    session, model, searches = setup(monkeypatch, tmp_path, found=False)
    state, log = run(session, {"topics": [ASK, "Y"]})
    assert model.kinds.count("topic_map") == 1  # the map was not regenerated
    assert msg("gate.research.nothing_found", focus="עובדות מעניינות מהרשת") in output()


def test_declined_search_stays_at_the_gate(monkeypatch, tmp_path, output):
    session, model, searches = setup(monkeypatch, tmp_path, found=True)
    run(session, {"topics": [ASK, "Y"]}, research_answer="N")
    assert model.kinds.count("research_ideas") == 1  # only the research before gate 1
    assert msg("gate.research.declined") in output()


def test_compliance_explains_and_suggests_a_file(monkeypatch, tmp_path, output):
    session, model, searches = setup(monkeypatch, tmp_path, found=True, lesson_type="compliance")
    state, log = run(session, {"topics": [ASK, "Y"]})
    assert searches == [] and msg("gate.research.ask") not in log
    from tests.test_navigation import gate_answers  # noqa: F401
    answers = [s.values.get("gate_answer") or "" for s in build_graph().get_state_history(cli.graph_config(session))]
    assert msg("gate.research.compliance") in output() or any(msg("gate.research.compliance") in a for a in answers)


def test_a_change_that_changes_nothing_is_said(monkeypatch, tmp_path, output):
    from agent.nodes import topics_change_note

    before = [{"name": "A", "objective": "o", "sources": []}]
    assert topics_change_note(before, before, "make it better", []) == msg("gate.change.nothing_topics")
    after = before + [{"name": "B", "objective": "o", "sources": []}]
    assert msg("gate.change.added", items="B") in topics_change_note(before, after, "add B", [])
