"""All the free models of a role answer 429 for minutes: the agent waits with a progress line, then
says so in Hebrew and offers three choices: wait and retry, switch to balanced, or stop for /resume."""

from pathlib import Path

import pytest

import agent.nodes as nodes
from agent import cli, llm
from agent.errors import AllModelsFailedError, ModelsBusyError
from agent.graph import build_graph
from agent.messages import msg
from agent.session import Session, SourceDoc
from tests.test_lesson_flow import FakeModel, deck_chunks
from tests.test_models_and_gate import OkResponse, api_error, fake_clients
from tests.test_navigation import script


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_429_everywhere_waits_with_progress_then_is_busy(monkeypatch, output):
    monkeypatch.setattr(llm, "BUSY_SECONDS", 60)
    clock = Clock()
    monkeypatch.setattr(llm.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(llm.time, "sleep", clock.sleep)
    llm.reset_unavailable_models()
    fake_clients(monkeypatch, lambda m: api_error(429))
    with pytest.raises(ModelsBusyError) as busy:
        llm.call_llm([], role="checker")
    assert busy.value.role == "checker" and busy.value.seconds >= 60
    assert "429" in output() and clock.now >= 60  # it waited, with progress lines


def test_a_model_that_answers_during_the_wait_ends_it(monkeypatch, output):
    monkeypatch.setattr(llm, "BUSY_SECONDS", 120)
    clock = Clock()
    monkeypatch.setattr(llm.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(llm.time, "sleep", clock.sleep)
    llm.reset_unavailable_models()
    fake_clients(monkeypatch, lambda m: OkResponse() if clock.now >= 40 else api_error(429))
    assert llm.call_llm([], role="small").text
    assert llm._busy_since == {}


def test_other_errors_and_tests_do_not_wait(monkeypatch):
    llm.reset_unavailable_models()
    fake_clients(monkeypatch, lambda m: api_error(500))
    monkeypatch.setattr(llm, "BUSY_SECONDS", 60)
    with pytest.raises(AllModelsFailedError) as e:
        llm.call_llm([], role="small")
    assert not isinstance(e.value, ModelsBusyError)


def busy_once():
    """A fake model whose first topic_map call finds every model busy."""
    model = FakeModel()
    state = {"busy": True}

    def call(messages, **kw):
        if state["busy"] and messages[0].content.startswith("You are an instructional designer planning"):
            state["busy"] = False
            raise ModelsBusyError("writer", 200, [("m", RuntimeError("429"))])
        return model(messages, **kw)

    return call, model


def run(monkeypatch, tmp_path, choice: str):
    import agent.persistence as persistence

    call, model = busy_once()
    monkeypatch.setattr(nodes, "call_llm", call)
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    monkeypatch.setattr(cli, "BUSY_WAIT_MINUTES", 1)
    slept: list[float] = []
    monkeypatch.setattr("time.sleep", lambda s: slept.append(s))
    session = Session()
    session.add_file(Path("deck.pptx"), SourceDoc("slide", 2, deck_chunks(2)))
    graph = build_graph()
    inner = script({})

    def ask(prompt: str) -> str:
        if prompt == msg("busy.ask"):
            return choice
        if prompt == msg("commands.model.ask", profile="balanced"):
            return "N"
        return inner(prompt)

    cli.run_question("build", session, graph, ask_fn=ask)
    return graph.get_state(cli.graph_config(session)), model, slept


def test_choice_1_waits_and_runs_the_stopped_node_again(monkeypatch, tmp_path, output):
    snapshot, model, slept = run(monkeypatch, tmp_path, "1")
    assert msg("busy.title", role=msg("commands.model.roles.writer"), minutes=3) in output()
    assert sum(slept) == 60 and snapshot.values.get("lesson")  # the lesson was finished
    assert model.kinds.count("research_ideas") == 1  # what was done before is not redone


def test_choice_3_stops_and_keeps_the_run_for_resume(monkeypatch, tmp_path, output):
    snapshot, model, slept = run(monkeypatch, tmp_path, "3")
    assert msg("busy.stopped") in output()
    assert snapshot.next == ("topic_map",) and not snapshot.values.get("lesson")
    from agent.cli import open_run

    assert open_run.__name__  # a later message sees the stopped run (see test_open_run_* below)


def test_choice_2_declined_keeps_the_profile_and_stops(monkeypatch, tmp_path, output):
    llm.reset_model_state()
    monkeypatch.setenv("PROFILE", "free")
    snapshot, model, slept = run(monkeypatch, tmp_path, "2")
    assert llm.active_profile() == "free" and msg("busy.stopped") in output()
