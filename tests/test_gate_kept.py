"""The demo's lost gate: the conversation waited at gate 1, the next message started a new run and
overwrote it. Now a message while a gate waits is the gate's answer, and a run that stopped in the
middle is never overwritten."""

from pathlib import Path

import pytest

import agent.nodes as nodes
from agent import cli
from agent.commands import CommandHandler
from agent.graph import build_graph
from agent.messages import msg
from agent.session import Session, SourceDoc
from tests.test_lesson_flow import FakeModel, deck_chunks
from tests.test_navigation import gate_answers, script


@pytest.fixture
def setup(monkeypatch, tmp_path):
    import agent.persistence as persistence

    model = FakeModel()
    monkeypatch.setattr(nodes, "call_llm", model)
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    session = Session()
    session.add_file(Path("deck.pptx"), SourceDoc("slide", 2, deck_chunks(2)))
    return session, model, build_graph()


def test_a_message_while_a_gate_waits_answers_the_gate(setup, monkeypatch, output):
    session, model, graph = setup
    cli.run_question("build", session, graph, ask_fn=script({"topics": ["exit"]}))  # paused at gate 1
    assert cli.open_run(session, graph) == "gate"
    handler = CommandHandler(session, graph=graph)
    monkeypatch.setattr(cli, "ask", script({"structure": ["Y"]}))  # the prompts after the first answer
    cli.run_turn("למה בחרת את הנושא הזה?", handler, graph)
    assert msg("cli.to_gate") in output()
    assert any("FAKE ANSWER" in a for a in gate_answers(graph, session))  # answered at gate 1, with the reasons
    assert model.kinds.count("scope") == 1  # not a new run
    assert model.kinds.count("topic_map") == 1


def test_a_run_stopped_in_the_middle_is_not_overwritten(setup, monkeypatch, output):
    session, model, graph = setup
    config = cli.graph_config(session)
    cli.run_question("build", session, graph, ask_fn=script({"topics": ["exit"]}))
    # as if the program stopped inside topic_map after gate 1 was answered
    graph.update_state(config, {"feedback": "x", "approved": False}, as_node="gate_topics")
    assert cli.open_run(session, graph) == "stopped"
    cli.run_turn("בנה לומדה אחרת", CommandHandler(session, graph=graph), graph)
    assert msg("cli.unfinished_run") in output()
    assert model.kinds.count("scope") == 1  # nothing new started


def test_a_why_question_after_the_run_gets_the_recorded_reasons(setup, output):
    session, model, graph = setup
    cli.run_question("build", session, graph, ask_fn=script({}, save="N"))
    reasons = cli.reasons_text(graph, session)
    assert "סיבה מזויפת" in reasons  # the type's reason, kept in the state
    payload_seen = []
    real = cli.run_graph

    def spy(session_, graph_, payload, *a, **k):
        payload_seen.append(payload)
        return True

    import agent.cli as cli_module

    cli_module.run_graph = spy
    try:
        cli.run_question("למה הפרדת בין X ל-Y?", session, graph)
    finally:
        cli_module.run_graph = real
    assert payload_seen[0]["context_reasons"] == reasons


def test_the_gate_answer_prompt_starts_from_the_reasons():
    assert "FIRST from the agent's recorded reasons" in nodes.GATE_QUESTION_PROMPT
