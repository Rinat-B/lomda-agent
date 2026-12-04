"""Finding 00: typed words at a gate are never turned into a default, and two motif candidates are not
the same emblem.

(a) Words typed at the motif question (or any numbered choice, or in the card's box with the approve
    button) go to the gate's classifier, and the chat bubble shows them as typed.
(b) Two candidates with the same icons: the second is asked again once; if it is still the same, one
    candidate is shown and the gate says why.
"""

from agent import motif
from agent.api.gates import ApiGates, answer_label
from agent.gates import ask_accepted_facts, ask_motif_choice, ask_review_gate, format_motifs
from agent.messages import msg
from agent.nodes import PALETTES
from tests.conftest import make_result

MOTIFS = [{"description": "א", "icons": ["hard-hat", "clipboard-check"]}, {"description": "ב", "icons": ["flag"]}]
STRUCTURE = {"lesson_type": "training", "screens": [], "motifs": []}
STRUCTURE_REQUEST = {"gate": "structure", "structure": STRUCTURE, "motifs": MOTIFS}
SAME = "המוטיבים זהים"


def quiet(*_a, **_k):
    return None


def scripted(answers):
    answers = list(answers)
    return lambda _prompt: answers.pop(0)


# ---- (a) the desktop app -------------------------------------------------------------------------
def test_words_typed_with_the_approve_button_go_to_the_classifier_with_the_motif():
    reply = ApiGates.resolve(STRUCTURE_REQUEST, {"action": "approve", "text": SAME, "motif_choice": 1})
    assert reply == {"text": SAME, "motif_choice": 1}  # never {"approved": True}


def test_the_approve_button_alone_still_approves():
    reply = ApiGates.resolve(STRUCTURE_REQUEST, {"action": "approve", "motif_choice": 1})
    assert reply == {"approved": True, "feedback": "", "motif_choice": 1}


def test_the_bubble_shows_what_was_typed_not_approved():
    event = {"kind": "review", "gate": "structure"}
    assert answer_label(event, {"action": "approve", "text": SAME}) == SAME
    assert answer_label(event, {"action": "approve"}) == msg("desktop.you.approved")


def test_words_with_yes_at_the_type_card_are_read_not_taken_as_yes():
    request = {"gate": "type", "proposed": "training"}
    assert ApiGates.resolve(request, {"action": "approve", "text": "למה הדרכה?"}) == {"text": "למה הדרכה?"}


# ---- (a) the CLI ---------------------------------------------------------------------------------
def test_words_at_the_motif_number_are_returned_for_the_classifier():
    assert ask_motif_choice(2, scripted([SAME]), quiet) == SAME
    assert ask_motif_choice(2, scripted(["תציע מוטיבים אחרים"]), quiet) == "תציע מוטיבים אחרים"
    assert ask_motif_choice(2, scripted(["2"]), quiet) == 1
    assert ask_motif_choice(2, scripted([""]), quiet) == 0
    assert ask_motif_choice(2, scripted(["7", "2"]), quiet) == 1  # a number out of range asks again


def test_words_at_the_facts_numbers_are_returned_for_the_classifier():
    facts = [{"id": "W1", "fact": "x"}]
    assert ask_accepted_facts(facts, scripted(["למה העובדה הזאת לא מאומתת?"]), quiet) == "למה העובדה הזאת לא מאומתת?"
    assert ask_accepted_facts(facts, scripted(["1"]), quiet) == ["W1"]
    assert ask_accepted_facts(facts, scripted(["5", ""]), quiet) == []


def test_cli_gate_2_y_then_words_at_the_motif_is_free_text_not_approval():
    reply = ask_review_gate(STRUCTURE_REQUEST, scripted(["Y", SAME]), quiet, quiet)
    assert reply == {"text": SAME}


# ---- (a) the gate node ---------------------------------------------------------------------------
def test_the_classifier_reads_the_motif_words_as_a_change(monkeypatch):
    import agent.nodes as nodes

    seen = {}

    def classify(text, gate, item_text, config):
        seen["text"] = text
        return "change", text

    monkeypatch.setattr(nodes, "classify_gate_reply", classify)
    monkeypatch.setattr(nodes, "interrupt", lambda request: {"text": SAME, "motif_choice": 1})
    state = {"structure": STRUCTURE, "motif_candidates": [], "gate_answer": None, "pending": None}
    update = nodes._review_gate("structure", state, {"configurable": {}})
    assert seen["text"] == SAME
    assert update["approved"] is False and update["feedback"] == SAME


def test_an_approval_read_from_words_keeps_the_chosen_motif(monkeypatch):
    import agent.nodes as nodes

    monkeypatch.setattr(nodes, "classify_gate_reply", lambda *a: ("approve", ""))
    monkeypatch.setattr(nodes, "interrupt", lambda request: {"text": "מעולה, השני", "motif_choice": 1})
    state = {"structure": STRUCTURE, "motif_candidates": [], "gate_answer": None, "pending": None}
    update = nodes._review_gate("structure", state, {"configurable": {}})
    assert update["approved"] is True and update["motif_choice"] == 1


# ---- (b) two candidates are not the same emblem -----------------------------------------------------
def reply(idea, icons, layout="pair"):
    import json

    return json.dumps({"idea": idea, "icons": icons, "accent": "primary", "layout": layout}, ensure_ascii=False)


def test_a_second_candidate_with_the_same_icons_is_asked_again_with_the_icons_to_avoid():
    prompts: dict[str, list] = {"x/a": [], "y/b": []}
    replies = {"x/a": [reply("סולם יציב", ["hard-hat", "clipboard-check"])],
               "y/b": [reply("בדיקה לפני עלייה", ["clipboard-check", "hard-hat"]), reply("שלוש נקודות", ["flag"], "badge")]}

    def call(messages, model):
        prompts[model].append(messages[-1].content)
        return make_result(text=replies[model].pop(0), model=model)

    found, failed = motif.candidates("סולמות", [], "training", PALETTES["training"], call, ["x/a", "y/b"])
    assert failed == {} and len(found) == 2
    assert set(found[0]["icons"]) != set(found[1]["icons"])
    assert "hard-hat" in prompts["y/b"][-1] and "different" in prompts["y/b"][-1]


def test_still_the_same_after_the_retry_shows_one_candidate_and_says_so():
    same = reply("סולם", ["hard-hat", "clipboard-check"])

    def call(messages, model):
        return make_result(text=same, model=model)

    found, _ = motif.candidates("סולמות", [], "training", PALETTES["training"], call, ["x/a", "y/b"])
    assert len(found) == 1 and found[0]["alone"] == "duplicate"
    text = format_motifs(found)
    assert msg("gate.structure.motif_candidates_title_one") in text
    # one candidate: the CLI does not ask which one
    assert ask_review_gate({**STRUCTURE_REQUEST, "motifs": found}, scripted(["Y"]), quiet, quiet) == {
        "approved": True, "feedback": ""}


def test_different_candidates_are_kept_as_they_came():
    replies = {"x/a": reply("סולם", ["hard-hat"], "single"), "y/b": reply("בדיקה", ["clipboard-check"], "single")}
    found, _ = motif.candidates("t", [], "training", PALETTES["training"],
                                lambda m, model: make_result(text=replies[model], model=model), ["x/a", "y/b"])
    assert [f["description"] for f in found] == ["סולם", "בדיקה"] and not any("alone" in f for f in found)
