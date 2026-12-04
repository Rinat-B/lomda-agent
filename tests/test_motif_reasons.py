"""The motif candidates' descriptions (what each emblem says) are the agent's recorded reasons for them:
"why these motifs?" at gate 2, or after the run, is answered from them. Fake models only."""

from agent.cli import reasons_text
from agent.graph import build_graph
from agent.nodes import _gate_item_text, motif_reasons_lines
from tests.test_lesson_flow import FAKE_INTENTS, FAKE_MOTIF, FakeModel, run_flow, session_with_deck  # noqa: F401

WHY = next(phrase for phrase, intent in FAKE_INTENTS if intent["decision"] == "QUESTION")
IDEA = "Winter road"  # the fake motif's idea (FAKE_MOTIF)


def test_fake_motif_has_the_idea():
    assert IDEA in FAKE_MOTIF


def test_why_these_motifs_at_gate_2_is_answered_from_their_descriptions(monkeypatch, session_with_deck):
    model = FakeModel()
    run_flow(monkeypatch, session_with_deck, ["Y", "Y", f"{WHY} motifs?", "Y"], model)
    answer_prompts = model.prompts_of("answer")
    assert answer_prompts, "the question was not answered"
    assert f"Motif candidate 1: {IDEA}" in answer_prompts[-1]
    assert "reason for each" in answer_prompts[-1]
    last = session_with_deck.last_run
    assert last["reasons"]["motifs"] == [c["description"] for c in last["motif_candidates"]]
    assert IDEA in last["reasons"]["motifs"][0] and len(set(last["reasons"]["motifs"])) == 2  # two different emblems


def test_reasons_after_the_run_include_the_motifs(monkeypatch, session_with_deck):
    graph = build_graph()
    monkeypatch.setattr("agent.nodes.call_llm", FakeModel())
    from agent.cli import run_question
    from tests.test_lesson_flow import scripted

    run_question("build me a lesson from the deck", session_with_deck, graph, ask_fn=scripted(["Y", "Y", "Y"]))
    text = reasons_text(graph, session_with_deck)
    assert f"Motif candidate 1: {IDEA}" in text and "Motif candidate 2: " in text


def test_item_text_falls_back_to_the_candidates():
    """Conversations saved before the reasons were recorded still answer from the candidates."""
    state = {"motif_candidates": [{"description": "A"}, {"description": "B"}],
             "structure": {"lesson_type": "training", "screens": [], "motifs": ["m"]}}
    assert motif_reasons_lines(state) == ["Motif candidate 1: A", "Motif candidate 2: B"]
    assert "Motif candidate 2: B" in _gate_item_text("structure", state)
    assert motif_reasons_lines({"reasons": {"motifs": ["X"]}, "motif_candidates": [{"description": "A"}]}) == [
        "Motif candidate 1: X"]
