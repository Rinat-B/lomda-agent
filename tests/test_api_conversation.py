"""Part B of the 1.12 fixes, through the desktop app's API with the fake model: every answer of the owner
is a chat bubble (free text as typed, a button as a short line); /resume lists every paused conversation
with its gate; '/resume N' and a bare number after the list pick one; the resumed conversation shows its
history (from the checkpoints) before the gate asks again; the version is shown."""

from agent.api.gates import ApiGates, answer_label
from agent.messages import msg
from tests.test_api import ANSWERS, api, drive, next_event, upload  # noqa: F401 - the api fixture

REQUEST = "build me a lesson from the deck"
QUESTION = "למה הנושא הראשון?"


def user_texts(runtime, after: int = 0) -> list[str]:
    return [e["text"] for e in runtime.bus.wait(after, 0.2) if e["type"] == "user"]


def pause_at_topics_after_a_question(client, runtime, after=0) -> tuple[str, int]:
    upload(client)
    client.post("/api/message", json={"text": REQUEST})
    gates, after = drive(client, runtime, after=after, stop_at="topics")
    client.post("/api/message", json={"text": QUESTION})  # answered at the gate, which asks again
    gate = next_event(runtime, after, ("gate",))
    client.post("/api/gate", json={"gate_id": gate["gate"]["id"], "action": "pause"})
    after = next_event(runtime, gate["id"], ("run_finished",))["id"]
    return runtime.session.thread_id, after


def test_every_answer_is_a_bubble(api):
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": REQUEST})
    gates, after = drive(client, runtime, stop_at="structure")
    gate = gates[-1]
    client.post("/api/gate", json={"gate_id": gate["id"], "action": "change", "text": "תוסיף המחשה למסך 3"})
    texts = user_texts(runtime)
    assert texts[0] == REQUEST
    assert texts.count(msg("desktop.you.approved")) >= 2  # type, clarify, topics: buttons
    assert texts[-1] == "תוסיף המחשה למסך 3"  # free text as typed


def test_button_labels():
    review = {"kind": "review", "options": []}
    assert answer_label(review, {"action": "approve"}) == msg("desktop.you.approved")
    assert answer_label({"kind": "yesno"}, {"action": "yes"}) == msg("desktop.you.yes")
    assert answer_label(review, {"action": "back", "target": "topics"}) == \
        msg("desktop.you.back", target=msg("gate.names.topics"))
    choice = {"kind": "clarify", "options": [{"value": "2", "label": "לומדה אחת"}]}
    assert answer_label(choice, {"action": "choice", "choice": "2"}) == msg("desktop.you.choice", label="לומדה אחת")
    assert answer_label(review, {"action": "change", "text": " טקסט "}) == "טקסט"


def test_research_confirm_in_the_desktop():
    request = {"gate": "topics", "confirm": {"kind": "research", "focus": "עובדות", "searches": 2, "cost": 0.014}}
    assert ApiGates.resolve(request, {"action": "yes"}) == {"confirmed": True}
    assert ApiGates.resolve(request, {"action": "no"}) == {"declined": True}
    from agent.api.gates import item_markdown

    assert item_markdown(request) == msg("gate.research.title", focus="עובדות", searches=2, cost=0.014)


def test_the_list_has_every_paused_conversation_with_its_gate(api):
    client, runtime = api
    first, after = pause_at_topics_after_a_question(client, runtime)
    client.post("/api/sessions/new")
    upload(client)
    client.post("/api/message", json={"text": REQUEST})
    gates, after = drive(client, runtime, after=after, stop_at="structure")
    client.post("/api/gate", json={"gate_id": gates[-1]["id"], "action": "pause"})
    after = next_event(runtime, after, ("run_finished",))["id"]
    listed = {s["thread_id"]: s for s in client.get("/api/sessions").json()["sessions"]}
    assert listed[first]["gate"] == "topics" and listed[runtime.session.thread_id]["gate"] == "structure"
    assert listed[first]["gate_label"] == msg("gate.names.topics")


def test_resume_n_shows_the_history_then_the_gate(api):
    client, runtime = api
    thread, after = pause_at_topics_after_a_question(client, runtime)
    client.post("/api/sessions/new")
    assert client.post("/api/message", json={"text": "/resume 1"}).json()["handled_as"] == "resume"
    gate = next_event(runtime, after, ("gate",))
    assert runtime.session.thread_id == thread and gate["gate"]["gate"] == "topics"
    replayed = [e for e in runtime.bus.wait(after, 0.2) if e["id"] < gate["id"]]
    history = [e for e in replayed if e.get("history")]
    users = [e["text"] for e in history if e["type"] == "user"]
    assert users[0] == REQUEST and QUESTION in users
    # 20: the whole conversation as it was shown, not only the owner's messages: node lines, the gate cards
    # (closed, with ids that cannot clash with the gate that asks now) and the agent's answer, in order
    kinds = [e["type"] for e in history]
    assert "node" in kinds and "gate" in kinds and "info" in kinds
    cards = [e["gate"] for e in history if e["type"] == "gate"]
    assert all(c["id"] < 0 and c["preview_url"] is None for c in cards)
    assert any("FAKE ANSWER" in (c.get("answer") or "") for c in cards)  # the agent's answer, on its card
    assert kinds.index("node") < kinds.index("gate")
    assert any(h.get("kind") == "gate_reply" for h in runtime.session.history)


def test_resume_without_a_transcript_rebuilds_cards_from_the_checkpoints(api):
    """A conversation from the CLI (no desktop transcript): the requests, the gate cards and the answers."""
    from agent.api.transcript import transcript_path

    client, runtime = api
    thread, after = pause_at_topics_after_a_question(client, runtime)
    client.post("/api/sessions/new")
    transcript_path(thread).unlink()
    assert client.post("/api/sessions/resume", json={"thread_id": thread}).json() == {"ok": True}
    gate = next_event(runtime, after, ("gate",))
    history = [e for e in runtime.bus.wait(after, 0.2) if e["id"] < gate["id"] and e.get("history")]
    users = [e["text"] for e in history if e["type"] == "user"]
    assert users[0] == REQUEST and QUESTION in users
    cards = [e["gate"] for e in history if e["type"] == "gate"]
    assert cards and cards[0]["gate"] == "type" and all(c["id"] < 0 for c in cards)
    assert any(c["gate"] == "topics" and c["markdown"] for c in cards)  # the map the owner saw
    assert any(e["type"] == "markdown" and "FAKE ANSWER" in e["text"] for e in history)
    # the rebuilt history went into the transcript: a second resume shows it again, then what came after
    client.post("/api/gate", json={"gate_id": gate["gate"]["id"], "action": "pause"})
    after = next_event(runtime, gate["id"], ("run_finished",))["id"]
    client.post("/api/sessions/new")
    assert client.post("/api/sessions/resume", json={"thread_id": thread}).json() == {"ok": True}
    again = next_event(runtime, after, ("gate",))
    second = [e for e in runtime.bus.wait(after, 0.2) if e["id"] < again["id"] and e.get("history")]
    assert [e["text"] for e in second if e["type"] == "user"][:len(users)] == users


def test_a_bare_number_after_the_list_picks_it(api):
    client, runtime = api
    thread, after = pause_at_topics_after_a_question(client, runtime)
    client.post("/api/sessions/new")
    client.post("/api/message", json={"text": "/resume"})  # the CLI's list; the UI opens it as buttons
    runtime.wait_idle(30)
    assert runtime.handler.resume_listed
    assert client.post("/api/message", json={"text": "1"}).json()["handled_as"] == "resume"
    assert next_event(runtime, after, ("gate",))["gate"]["gate"] == "topics" and runtime.session.thread_id == thread


def test_a_change_at_gate_1_says_what_changed_or_that_nothing_did(api):
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": REQUEST})
    gates, after = drive(client, runtime, stop_at="topics")
    client.post("/api/gate", json={"gate_id": gates[-1]["id"], "action": "change", "text": "להוסיף נושא על צמיגים"})
    first = next_event(runtime, after, ("gate",))
    note = first["gate"]["change_note"]  # TIRES is built from slides the map already cites
    assert note == msg("gate.change.split", items="TIRES")
    assert first["gate"]["markdown"].startswith(f"**{note}**")
    client.post("/api/gate", json={"gate_id": first["gate"]["id"], "action": "change", "text": "עוד צמיגים"})
    second = next_event(runtime, first["id"], ("gate",))  # the fake returns the same map
    assert second["gate"]["change_note"] == msg("gate.change.nothing_topics")


def test_a_web_request_in_the_change_box_offers_the_search(api):
    """rc3, 2.12: the change box sent {"approved": false, "feedback"} and the map was rebuilt from the
    file with no offer to search. Now the words alone bring the [Y/N] proposal with its cost."""
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": REQUEST})
    gates, after = drive(client, runtime, stop_at="topics")
    text = "אני רוצה גם מידע עדכני מהאינטרנט על אבטחת מידע בעמותות"
    client.post("/api/gate", json={"gate_id": gates[-1]["id"], "action": "change", "text": text})
    proposal = next_event(runtime, after, ("gate",))
    assert proposal["gate"]["kind"] == "confirm"
    assert text in proposal["gate"]["markdown"] and "0.014" in proposal["gate"]["markdown"]
