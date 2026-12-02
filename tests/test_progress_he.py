"""Finding 13 (2.12): the desktop showed node names in English for a long time (package_type,
package_offer, package_research) and nothing while the research ran. Every node now has a Hebrew name,
shown in both interfaces, and the research says what it does as it goes: the query, the source it
checks, and whether it was verified or rejected and why."""

import json

from agent import research
from agent.graph import build_graph
from agent.messages import msg, msg_or_none
from agent.nodes import node_label, node_line
from agent.research import SearchResult, run_research
from tests.conftest import make_result
from tests.test_research import GOV, PAGE, QUOTE


def test_every_node_has_a_hebrew_name():
    names = [n for n in build_graph().get_graph().nodes if not n.startswith("__")] + ["injection_guard"]
    missing = [n for n in names if node_label(n) == n]
    assert missing == []
    for n in ("package_type", "package_offer", "package_research", "gate_package"):
        assert msg_or_none(f"report.nodes.{n}")


def test_the_spec_line_stays_and_the_hebrew_follows():
    state = {"structure": {"screens": [{"number": i} for i in range(1, 9)]}, "written_groups": 0}
    line = node_line("package_research")
    assert line.startswith("[INFO] Entering Node: package_research — ")
    assert line.endswith(msg("report.nodes.package_research"))
    write = node_line("fix_screens", {"review_round": 0})
    assert write.startswith("[INFO] Entering Node: fix_screens (round 1 of 2) — ")
    assert write.endswith(msg("progress.detail.round", round=1, total=2))
    assert node_line("write_lesson", state).startswith("[INFO] Entering Node: write_lesson (screens")


def test_the_desktop_shows_only_the_hebrew():
    from agent.api.runtime import Runtime

    events = []

    class Bus:
        def emit(self, kind, **fields):
            events.append((kind, fields))

    runtime = Runtime.__new__(Runtime)
    runtime.bus = Bus()
    runtime.emit_line(node_line("fix_screens", {"review_round": 0}))
    kind, fields = events[-1]
    assert kind == "node" and fields["name"] == "fix_screens" and fields["detail"] is None
    assert fields["label"] == f"{msg('report.nodes.fix_screens')}: {msg('progress.detail.round', round=1, total=2)}"
    runtime.emit_line("[INFO] Entering Node: write_lesson (screens 1-4)")  # an older line: still parsed
    assert events[-1][1]["detail"] == "screens 1-4"


def test_research_says_what_it_does_as_it_goes(monkeypatch):
    def small(messages):
        system = messages[0].content
        if system.startswith("You plan web research"):
            return make_result(text=json.dumps({"ideas": [{"idea": "i", "kind": "data", "query": "סולמות בעבודה"}]},
                                               ensure_ascii=False))
        if system.startswith("You compare"):
            return make_result(text='{"findings": [], "ideas": []}')
        return make_result(text='{"injection": false}')

    facts = [{"fact": "f1", "quote": QUOTE, "url": GOV, "title": "t", "kind": "data"},
             {"fact": "f2", "quote": QUOTE, "url": "https://shop.example.com/x", "title": "t", "kind": "data"}]

    def search(messages):
        return SearchResult(json.dumps({"facts": facts}), [], "m")

    lines: list[str] = []
    run = run_research("סולמות", "", small, search, fetch=lambda url: PAGE, render=lambda url: PAGE,
                       config={**research.research_config(), "open_ideas": 1, "gap_ideas": 0},
                       progress=lines.append)
    assert lines[0] == msg("progress.searching", query="סולמות בעבודה")
    assert msg("progress.checking", index=1, total=2, site="gov.il") in lines
    assert msg("progress.verified", site="gov.il") in lines
    rejected = [line for line in lines if line.startswith(msg("progress.rejected_plain", reason=""))]
    assert rejected and "shop.example.com" in rejected[0] and "not an official" not in rejected[0]
    assert [f["status"] for f in run.facts] == ["verified", "rejected"]


def test_the_report_lists_every_rejected_source_with_its_reason():
    from agent.report import web_lines

    facts = [{"id": "W1", "status": "rejected", "site": "shop.example.com", "url": "https://shop.example.com/a",
              "fact": "f", "reason": "shop.example.com: not an official, academic or recognised safety/health source"},
             {"id": "W2", "status": "unverified", "site": "gov.il", "url": "https://www.gov.il/b", "fact": "g",
              "reason": "page not loaded: HTTP 403"}]
    text = "\n".join(web_lines({"web_facts": facts, "research": {"searches": 3}}, {"screens": []}))
    assert msg("report.web_rejected_title") in text and "https://shop.example.com/a" in text
    assert msg("report.web_unverified_title") in text and "https://www.gov.il/b" in text
    assert "not an official" not in text and "page not loaded" not in text
