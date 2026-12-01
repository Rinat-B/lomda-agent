"""The real-document run: every other-family checker answered 429, and 9 checks did not run. Now a check
runs on the writer's family (marked less independent), and when no model answers at all, gate 3 warns
before the approval."""

from pathlib import Path

import agent.nodes as nodes
from agent import cli
from agent.errors import AllModelsFailedError
from agent.gates import format_review
from agent.graph import build_graph
from agent.messages import msg
from agent.session import Session, SourceDoc
from tests.test_lesson_flow import FakeModel, deck_chunks, prompt_kind
from tests.test_navigation import gate_answers, script


def is_check(messages) -> bool:
    return prompt_kind(messages[0].content) in ("check", "single_answer", "illustration_logic")


def run(monkeypatch, tmp_path, checker_ok: set[str]):
    """Writers baidu/nvidia; checkers google (429) then nvidia; `checker_ok` = families that answer."""
    import agent.llm as llm
    import agent.persistence as persistence

    model = FakeModel()
    used: list[str] = []

    def call(messages, **kw):
        if is_check(messages):
            models = kw.get("models") or []
            used.extend(models)
            if not any(m.split("/")[0] in checker_ok for m in models):
                raise AllModelsFailedError([(m, RuntimeError("Error code: 429")) for m in models])
        result = model(messages, **kw)
        if prompt_kind(messages[0].content) == "write":
            result.model = "nvidia/w2:free"  # the lesson was written by the nvidia family
        return result

    monkeypatch.setattr(llm, "load_models", lambda role="writer": {
        "writer": ["baidu/w:free", "nvidia/w2:free"], "checker": ["google/c:free", "nvidia/c2:free"],
        "small": ["nvidia/s:free"]}[role])
    monkeypatch.setattr(nodes, "call_llm", call)
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    session = Session()
    session.add_file(Path("deck.pptx"), SourceDoc("slide", 2, deck_chunks(2)))
    graph = build_graph()
    cli.run_question("build", session, graph, ask_fn=script({}))
    return graph, session, used


def test_google_busy_the_checks_run_on_the_writers_family_and_say_so(monkeypatch, tmp_path, output):
    graph, session, used = run(monkeypatch, tmp_path, checker_ok={"nvidia"})
    review = graph.get_state(cli.graph_config(session)).values["review"]
    assert review["failed"] == {}  # every check ran
    assert review["same_family"] and "nvidia/c2:free" in used
    summary = nodes.review_summary(graph.get_state(cli.graph_config(session)).values)
    assert msg("gate.review.less_independent", families=", ".join(summary["same_family"])) in format_review(summary)


def test_no_checker_at_all_warns_at_gate_3_before_the_approval(monkeypatch, tmp_path, output):
    graph, session, used = run(monkeypatch, tmp_path, checker_ok=set())
    state = graph.get_state(cli.graph_config(session)).values
    assert state["review"]["failed"]  # nothing could check
    text = format_review(nodes.review_summary(state))
    assert "⚠️" in text and text.index("⚠️") < text.index(msg("gate.review.open_title"))
