"""A training deck and a mandatory procedure in one conversation: the agent asks whether to build one
lesson or separate ones, and never mixes them silently."""

from pathlib import Path

import pytest

import agent.nodes as nodes
from agent import cli
from agent.graph import build_graph
from agent.messages import msg
from agent.session import Session, SourceDoc
from tests.test_lesson_flow import FakeModel
from tests.test_navigation import script


def chunks(file: str, word: str) -> list[dict]:
    return [{"text": f"{word} rule {i}: always check {word} before work.", "kind": "body",
             "locator": {"file": file, "slide" if file.endswith("pptx") else "paragraph": i}} for i in (1, 2)]


@pytest.fixture
def mixed(monkeypatch, tmp_path):
    import agent.persistence as persistence

    session = Session()
    session.add_file(Path("deck.pptx"), SourceDoc("slide", 2, chunks("deck.pptx", "tyres")))
    session.add_file(Path("policy.docx"), SourceDoc("paragraph", 2, chunks("policy.docx", "privacy")))
    model = FakeModel()
    monkeypatch.setattr(nodes, "call_llm", model)
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    return session, model, build_graph()


def run(session, graph, choice: str):
    log: list[str] = []
    inner = script({})

    def ask(prompt: str) -> str:
        log.append(prompt)
        if prompt == msg("conversation.files_ask"):
            return choice
        return inner(prompt)

    cli.run_question("build", session, graph, ask_fn=ask)
    return graph.get_state(cli.graph_config(session)).values, log


def test_separate_lessons_use_only_the_files_of_the_confirmed_type(mixed, output):
    session, model, graph = mixed
    state, log = run(session, graph, "2")
    assert msg("conversation.files_ask") in log
    assert state["file_kinds"] == {"deck.pptx": "training", "policy.docx": "compliance"}
    assert state["source_files"] == ["deck.pptx"]
    topic_prompt = model.prompts_of("topic_map")[0]
    assert "tyres" in topic_prompt and "privacy" not in topic_prompt  # the procedure is not mixed in
    assert all("privacy" not in u for u in model.prompts_of("write"))
    assert any(s["when"] == "start" and "policy.docx" in s["text"] for s in state["suggestions"])


def test_one_lesson_from_all_files_when_the_owner_says_so(mixed, output):
    session, model, graph = mixed
    state, _ = run(session, graph, "1")
    assert state["source_files"] is None
    assert "privacy" in model.prompts_of("topic_map")[0] and "tyres" in model.prompts_of("topic_map")[0]


def test_files_of_one_kind_are_not_asked_about(monkeypatch, tmp_path, output):
    import agent.persistence as persistence

    session = Session()
    session.add_file(Path("a.pptx"), SourceDoc("slide", 2, chunks("a.pptx", "tyres")))
    session.add_file(Path("b.pptx"), SourceDoc("slide", 2, chunks("b.pptx", "fog")))
    monkeypatch.setattr(nodes, "call_llm", FakeModel())
    monkeypatch.setattr(cli, "open_preview", lambda path: None)
    monkeypatch.setattr(persistence, "output_dir", lambda: tmp_path / "output")
    state, log = run(session, build_graph(), "1")
    assert msg("conversation.files_ask") not in log and state["source_files"] is None
