"""Findings 18, 20, 21 of the rc4 manual check, through the desktop API with the fake model:
18 the busy modal's three buttons answer the interrupt (no CLI text in the desktop);
21 a resume of a run stopped inside a node says what runs again and why, with [Y/N] when it costs.
(20, the full history on resume, is in tests/test_api_conversation.py.)"""

import time

from agent.api import fake_llm
from agent.messages import msg
from tests.test_api import TIMEOUT, api, next_event, upload  # noqa: F401 - the api fixture

REQUEST = "build me a lesson from the deck"
CLI_ONLY = ("/resume", "כתבו 1, 2 או 3", "[Y/N]", "1 =", "2 =")


def shown_texts(runtime, after: int = 0) -> list[str]:
    return [str(e.get("text") or (e.get("gate") or {}).get("markdown") or (e.get("gate") or {}).get("question") or "")
            for e in runtime.bus.since(after)]


def busy_at_research(client, runtime):
    """A new lesson whose first model call after gate "clarify" (in the research node) hits a fake 429
    from every free model: the busy modal waits."""
    upload(client)
    client.post("/api/message", json={"text": REQUEST})
    after = 0
    while True:
        event = next_event(runtime, after, ("gate",))
        after = event["id"]
        if event["gate"]["kind"] == "choice":
            return event
        if event["gate"]["gate"] == "clarify":
            client.post("/api/fake/busy", params={"times": 1})
        client.post("/api/gate", json={"gate_id": event["gate"]["id"], "action": "approve"})


def test_fake_busy_is_for_the_fake_mode_only(api):
    client, runtime = api
    runtime.fake = False
    assert client.post("/api/fake/busy").status_code == 404
    runtime.fake = True
    assert client.post("/api/fake/busy", params={"times": 0}).json() == {"ok": True}


def test_busy_button_1_tries_again_and_the_run_goes_on(api):
    client, runtime = api
    modal = busy_at_research(client, runtime)
    gate = modal["gate"]
    assert gate["title"] == msg("desktop.gate.titles.busy")
    assert [o["label"] for o in gate["options"]] == [msg(f"desktop.ui.busy_options.{v}") for v in "123"]
    r = client.post("/api/gate", json={"gate_id": gate["id"], "action": "choice", "choice": "1"})
    assert r.json() == {"ok": True}
    closed = next_event(runtime, modal["id"], ("gate_closed",))
    assert closed["gate_id"] == gate["id"]  # the modal closes on the first click
    nxt = next_event(runtime, closed["id"], ("gate",))
    assert nxt["gate"]["gate"] == "topics"  # research ran again and the lesson went on
    assert any(e["type"] == "user" and e["text"] == msg("desktop.you.choice", label=gate["options"][0]["label"])
               for e in runtime.bus.since(modal["id"]))
    assert not any(t in text for text in shown_texts(runtime) for t in CLI_ONLY)


def test_busy_button_2_switches_to_balanced_after_its_yes(api):
    from agent import llm

    client, runtime = api
    modal = busy_at_research(client, runtime)
    client.post("/api/gate", json={"gate_id": modal["gate"]["id"], "action": "choice", "choice": "2"})
    confirm = next_event(runtime, modal["id"], ("gate",))["gate"]
    assert confirm["kind"] == "yesno" and "balanced" in confirm["markdown"] and "[Y/N]" not in confirm["markdown"]
    client.post("/api/gate", json={"gate_id": confirm["id"], "action": "yes"})
    nxt = next_event(runtime, modal["id"], ("gate",))
    while nxt["gate"]["id"] == confirm["id"]:
        nxt = next_event(runtime, nxt["id"], ("gate",))
    assert llm.active_profile() == "balanced" and nxt["gate"]["gate"] == "topics"
    llm.set_profile("free")


def test_busy_button_3_stops_with_desktop_words(api):
    client, runtime = api
    modal = busy_at_research(client, runtime)
    client.post("/api/gate", json={"gate_id": modal["gate"]["id"], "action": "choice", "choice": "3"})
    done = next_event(runtime, modal["id"], ("run_finished",))
    lines = [e["text"] for e in runtime.bus.since(modal["id"]) if e["type"] == "line" and e["id"] < done["id"]]
    assert msg("desktop.ui.busy_stopped") in lines and msg("busy.stopped") not in lines
    assert runtime.gates.pending is None
    assert not any(t in text for text in shown_texts(runtime) for t in CLI_ONLY)


def test_a_bad_choice_keeps_the_modal_with_a_desktop_hint(api):
    client, runtime = api
    modal = busy_at_research(client, runtime)
    client.post("/api/gate", json={"gate_id": modal["gate"]["id"], "action": "choice", "choice": "7"})
    deadline = time.monotonic() + TIMEOUT
    while not any(e["type"] == "line" and e.get("gate_id") == modal["gate"]["id"] for e in runtime.bus.since(0)):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    hint = [e["text"] for e in runtime.bus.since(0) if e.get("gate_id") == modal["gate"]["id"]]
    assert hint == [msg("desktop.ui.busy_again")] and runtime.gates.pending["id"] == modal["gate"]["id"]
    client.post("/api/gate", json={"gate_id": modal["gate"]["id"], "action": "choice", "choice": "3"})
    runtime.wait_idle(TIMEOUT)


def stopped_in_research(client, runtime) -> tuple[str, int]:
    modal = busy_at_research(client, runtime)
    client.post("/api/gate", json={"gate_id": modal["gate"]["id"], "action": "choice", "choice": "3"})
    done = next_event(runtime, modal["id"], ("run_finished",))
    thread = runtime.session.thread_id
    client.post("/api/sessions/new")
    return thread, done["id"]


def test_resume_after_a_stop_in_research_says_why_and_asks_the_cost(api):
    from agent.cli import rerun_cost

    client, runtime = api
    thread, after = stopped_in_research(client, runtime)
    assert client.post("/api/sessions/resume", json={"thread_id": thread}).json() == {"ok": True}
    ask = next_event(runtime, after, ("gate",))
    notice = [e["text"] for e in runtime.bus.since(after) if e["type"] == "line" and e["id"] < ask["id"]]
    expected = msg("resume.rerun", node=msg("report.nodes.research"), reason=msg("resume.reason.busy"))
    assert expected in notice
    question = ask["gate"]
    assert question["kind"] == "yesno" and "[Y/N]" not in question["markdown"]
    cost = float(question["markdown"].split("$")[1].split(" ")[0])
    assert cost > 0  # the web searches cost also on the free profile
    client.post("/api/gate", json={"gate_id": question["id"], "action": "yes"})
    nxt = next_event(runtime, ask["id"], ("gate",))
    assert nxt["gate"]["gate"] == "topics"
    assert rerun_cost("topic_map", {}, runtime.session) == 0  # no search, free models: no question


def test_resume_no_keeps_it_stopped(api):
    client, runtime = api
    thread, after = stopped_in_research(client, runtime)
    client.post("/api/sessions/resume", json={"thread_id": thread})
    ask = next_event(runtime, after, ("gate",))
    client.post("/api/gate", json={"gate_id": ask["gate"]["id"], "action": "no"})
    done = next_event(runtime, ask["id"], ("run_finished",))
    lines = [e["text"] for e in runtime.bus.since(ask["id"]) if e["type"] == "line" and e["id"] < done["id"]]
    assert msg("resume.rerun_declined") in lines
    from agent.persistence import paused_conversations

    assert thread in {p.thread_id for p in paused_conversations(runtime.graph, runtime.store)}
