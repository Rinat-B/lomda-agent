"""The desktop app's local API (agent/api) with the fake model: no model call, no network."""

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import persistence
from agent.api import fake_llm
from agent.api.events import EventBus, sse_format, sse_stream
from agent.api.runtime import Runtime
from agent.api.server import create_app
from agent.graph import build_graph
from agent.messages import msg

FIXTURES = Path(__file__).parent / "fixtures"
TIMEOUT = 60


@pytest.fixture
def api(monkeypatch, tmp_path, fake_mcp):
    monkeypatch.setattr(persistence, "data_dir", lambda: tmp_path / "data")
    monkeypatch.setenv("LOMDA_SETTINGS_FILE", str(tmp_path / "app" / "settings.json"))
    fake_llm.install(monkeypatch.setattr)
    runtime = Runtime(build_graph(), fake_mcp, persistence.ConversationStore(tmp_path / "db.sqlite"), fake=True)
    runtime.install(monkeypatch.setattr)
    client = TestClient(create_app(runtime))
    yield client, runtime
    if runtime.gates.pending is not None:
        runtime.gates.answer(None, {"action": "pause"})
    runtime.wait_idle(TIMEOUT)


def next_event(runtime: Runtime, after: int, types: tuple[str, ...]) -> dict:
    """The first event of one of these types after id `after`."""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        for event in runtime.bus.wait(after, 1.0):
            after = event["id"]
            if event["type"] in types and not event.get("history"):  # not a resumed conversation's past
                return event
    raise AssertionError(f"no {types} event")


def upload(client, name="sample.pptx"):
    with (FIXTURES / name).open("rb") as f:
        return client.post("/api/files", files=[("files", (name, f.read()))])


ANSWERS = {
    "type": {"action": "approve"},
    "clarify": {"action": "approve"},
    "topics": {"action": "approve"},
    "structure": {"action": "approve", "motif_choice": 1},
    "browser_check": {"action": "no"},
    "review": {"action": "approve"},
    "write_files": {"action": "yes"},
}


def drive(client, runtime, answers=ANSWERS, after=0, stop_at=None) -> tuple[list[dict], int]:
    """Answer every gate with `answers` until the run finishes (or a gate named stop_at waits)."""
    gates = []
    while True:
        event = next_event(runtime, after, ("gate", "run_finished"))
        after = event["id"]
        if event["type"] == "run_finished":
            return gates, after
        gate = event["gate"]
        gates.append(gate)
        if gate["gate"] == stop_at:
            return gates, after
        r = client.post("/api/gate", json={"gate_id": gate["id"], **answers[gate["gate"]]})
        assert r.status_code == 200, r.text


def test_health_state_help_model(api):
    client, _ = api
    from agent._version import __version__

    assert client.get("/api/health").json() == {"ok": True, "fake": True, "version": __version__}
    state = client.get("/api/state").json()
    assert state["busy"] is False and state["gate"] is None and state["fake"] is True
    help_ = client.get("/api/help").json()
    assert help_["markdown"] == msg("desktop.help")
    model = client.get("/api/model").json()
    assert model["profile"] in [p["name"] for p in model["profiles"]]
    assert [r["role"] for r in model["roles"]] == ["writer", "checker", "small"]


def test_model_switch(api):
    client, runtime = api
    names = [p["name"] for p in client.get("/api/model").json()["profiles"]]
    other = next(n for n in names if n != client.get("/api/model").json()["profile"])
    assert client.post("/api/model", json={"profile": other}).json() == {"ok": True, "profile": other}
    assert client.get("/api/model").json()["profile"] == other
    r = client.post("/api/model", json={"profile": "nope"})
    assert r.status_code == 400 and r.json()["message"] == msg("desktop.errors.unknown_profile", profile="nope")


def test_mcp_list_and_auth(api):
    client, runtime = api
    servers = client.get("/api/mcp").json()["servers"]
    assert servers[0]["name"] == "source-reader" and servers[0]["connected"]
    assert servers[0]["tools"][0]["name"] == "read_source"
    r = client.post("/api/mcp/auth", json={"name": "source-reader", "secret": "s3cret"})
    assert r.json()["ok"] and runtime.mcp.credentials == {"source-reader": "s3cret"}
    assert client.post("/api/mcp/auth", json={"name": "nope", "secret": "x"}).status_code == 404


def test_settings_saves_the_key_outside_the_repo(api, monkeypatch, tmp_path):
    client, _ = api
    monkeypatch.setenv("OPENROUTER_API_KEY", "placeholder")  # restored after the test
    assert client.post("/api/settings", json={"openrouter_api_key": "bad key"}).status_code == 400
    r = client.post("/api/settings", json={"openrouter_api_key": "sk-or-v1-abcd1234"})
    assert r.json() == {"ok": True, "key_hint": "1234"}
    assert "sk-or-v1-abcd1234" in (tmp_path / "app" / "settings.json").read_text(encoding="utf-8")
    assert client.get("/api/settings").json()["key_set"] is True


def test_summary_empty_then_upload(api):
    client, runtime = api
    r = client.get("/api/summary")
    assert r.status_code == 404 and r.json()["message"] == msg("desktop.errors.summary_empty")
    r = upload(client)
    assert r.json()["ok"] and r.json()["files"][0]["name"] == "sample.pptx"
    assert any(e["type"] == "line" and "sample.pptx" in e["text"] for e in runtime.bus.since(0))
    assert any(e["type"] == "node" and e["name"] == "injection_guard" for e in runtime.bus.since(0))
    r = client.get("/api/summary")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "sample.pptx" in r.text


def test_whole_lesson_through_the_api(api):
    client, runtime = api
    upload(client)
    r = client.post("/api/message", json={"text": "build me a lesson from the deck"})
    assert r.json() == {"ok": True, "handled_as": "run"}
    gates, after = drive(client, runtime)
    names = [g["gate"] for g in gates]
    assert names[:4] == ["type", "clarify", "topics", "structure"]
    assert names[-2:] == ["review", "write_files"]
    by_name = {g["gate"]: g for g in gates}
    assert by_name["topics"]["kind"] == "review" and by_name["topics"]["markdown"]
    assert by_name["topics"]["title"] == msg("desktop.gate.titles.topics")
    assert by_name["structure"]["back_targets"] == ["topics"]
    assert by_name["review"]["back_targets"] == ["topics", "structure"]
    assert by_name["write_files"]["kind"] == "yesno"
    preview = by_name["review"]["preview_url"]
    assert preview and client.get(preview).status_code == 200
    events = runtime.bus.since(0)
    nodes = [e["name"] for e in events if e["type"] == "node"]
    assert {"scope_check", "topic_map", "write_lesson", "write_files"} <= set(nodes)
    assert any(e["type"] == "cost" for e in events)
    saved = [e for e in events if e["type"] == "lesson_saved"]
    assert saved and saved[0]["url"].startswith("/api/output/")
    assert client.get(saved[0]["url"]).status_code == 200
    cost = client.get("/api/cost").json()
    assert cost["total"]["calls"] > 0 and cost["by_node"] and cost["by_model"]
    assert runtime.session.last_run and runtime.session.last_run["motif"] is not None


def test_change_without_text_asks_again_then_revises(api):
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": "build me a lesson from the deck"})
    gates, after = drive(client, runtime, stop_at="topics")
    topics = gates[-1]
    client.post("/api/gate", json={"gate_id": topics["id"], "action": "change"})
    warning = next_event(runtime, after, ("line",))
    assert warning["style"] == "warning" and warning["gate_id"] == topics["id"]
    assert runtime.gates.pending["id"] == topics["id"]  # still the same gate
    client.post("/api/gate", json={"gate_id": topics["id"], "action": "change", "text": "add a topic on tires"})
    again = next_event(runtime, warning["id"], ("gate",))["gate"]
    assert again["gate"] == "topics" and again["id"] != topics["id"]
    assert "TIRES" in again["markdown"]


def test_a_chat_message_at_a_gate_is_its_free_text(api):
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": "build me a lesson from the deck"})
    gates, after = drive(client, runtime, stop_at="topics")
    r = client.post("/api/message", json={"text": "למה הנושא הראשון?"})
    assert r.json()["handled_as"] == "gate"
    again = next_event(runtime, after, ("gate",))["gate"]
    assert again["gate"] == "topics" and "FAKE ANSWER" in again["answer"]
    assert client.post("/api/message", json={"text": "/cost"}).json()["handled_as"] == "command"


def test_going_back_from_the_structure_gate(api):
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": "build me a lesson from the deck"})
    gates, after = drive(client, runtime, stop_at="structure")
    proposal = client.get("/api/gate/back", params={"target": "topics"}).json()
    assert proposal["ok"] and proposal["text"].startswith(msg("gate.back.title.topics"))
    assert client.get("/api/gate/back", params={"target": "review"}).status_code == 409
    client.post("/api/gate", json={"gate_id": gates[-1]["id"], "action": "back", "target": "topics"})
    back = next_event(runtime, after, ("gate",))["gate"]
    assert back["gate"] == "topics"


def test_pause_resume_and_new(api):
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": "build me a lesson from the deck"})
    gates, after = drive(client, runtime, stop_at="topics")
    thread = runtime.session.thread_id
    client.post("/api/gate", json={"gate_id": gates[-1]["id"], "action": "pause"})
    after = next_event(runtime, after, ("run_finished",))["id"]
    paused = client.get("/api/sessions").json()["sessions"]
    assert [p["thread_id"] for p in paused] == [thread] and paused[0]["gate"] == "topics"
    assert client.post("/api/sessions/new").json()["ok"]
    assert runtime.session.thread_id != thread and runtime.files() == []
    assert client.post("/api/sessions/resume", json={"thread_id": thread}).json() == {"ok": True}
    gate = next_event(runtime, after, ("gate",))["gate"]
    assert gate["gate"] == "topics" and runtime.files()[0]["name"] == "sample.pptx"
    assert client.post("/api/sessions/resume", json={"thread_id": "nope"}).status_code == 409


def test_busy_and_no_gate(api):
    client, runtime = api
    assert client.post("/api/gate", json={"action": "approve"}).status_code == 409
    release = threading.Event()
    runtime._start(release.wait)
    try:
        r = client.post("/api/message", json={"text": "hello"})
        assert r.status_code == 409 and r.json()["message"] == msg("desktop.errors.busy")
    finally:
        release.set()
    runtime.wait_idle(TIMEOUT)


def test_errors_are_events(api):
    _, runtime = api
    runtime.emit_line("[ERROR] Node: x - what - todo")
    runtime.emit_line("[INFO] Entering Node: write_lesson (screens 1-4)")
    runtime.emit_line("[INFO] research: 2 searches")
    events = runtime.bus.since(0)
    assert events[-1] == {**events[-1], "type": "info", "text": "research: 2 searches"}
    events = events[:-1]
    assert events[-2]["type"] == "error"
    assert events[-1] == {**events[-1], "type": "node", "name": "write_lesson", "detail": "screens 1-4",
                          "label": msg("report.nodes.write_lesson")}


def test_sse_stream_replays_after_an_id():
    bus = EventBus()
    for i in range(3):
        bus.emit("line", text=f"t{i}")
    stop = threading.Event()
    stream = sse_stream(bus, after=1, stop=stop, keepalive=0.05)
    assert next(stream).startswith("retry:")
    first = next(stream)
    assert first == sse_format(bus.since(1)[0]) and "id: 2\nevent: line\n" in first
    assert "id: 3" in next(stream)
    assert next(stream) == ": keepalive\n\n"
    stop.set()


def test_busy_models_ask_in_a_modal(api):
    """agent.cli.handle_busy's 1/2/3 and the [Y/N] for balanced come to the UI, not stdin."""
    import agent.cli as cli
    from agent import llm
    from agent.errors import ModelsBusyError

    client, runtime = api
    busy = ModelsBusyError("writer", 200, [])
    results = []
    runtime._start(lambda: results.append(
        cli.handle_busy(busy, runtime.session, runtime.graph, store=None, sleep=lambda s: None)))
    choice = next_event(runtime, 0, ("gate",))["gate"]
    assert choice["kind"] == "choice" and [o["value"] for o in choice["options"]] == ["1", "2", "3"]
    client.post("/api/gate", json={"gate_id": choice["id"], "action": "choice", "text": "7"})
    deadline = time.monotonic() + TIMEOUT
    while not any(e["type"] == "line" and e.get("gate_id") == choice["id"] for e in runtime.bus.since(0)):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert runtime.gates.pending["id"] == choice["id"]  # still asking
    mark = runtime.bus.last_id
    client.post("/api/gate", json={"gate_id": choice["id"], "action": "choice", "text": "2"})
    confirm = next_event(runtime, mark, ("gate",))["gate"]
    assert confirm["kind"] == "yesno" and "balanced" in confirm["markdown"]
    client.post("/api/gate", json={"gate_id": confirm["id"], "action": "yes"})
    runtime.wait_idle(TIMEOUT)
    assert results == [True] and llm.active_profile() == "balanced"


def test_a_message_to_a_paused_gate_answers_it(api):
    """A message to a conversation that stands at a gate from an earlier run (cli.answer_first)."""
    client, runtime = api
    upload(client)
    client.post("/api/message", json={"text": "build me a lesson from the deck"})
    gates, after = drive(client, runtime, stop_at="topics")
    client.post("/api/gate", json={"gate_id": gates[-1]["id"], "action": "pause"})
    after = next_event(runtime, after, ("run_finished",))["id"]
    assert client.post("/api/message", json={"text": "למה הנושא הראשון?"}).json()["handled_as"] == "run"
    shown = next_event(runtime, after, ("gate",))  # the gate again; the message is its first answer
    again = next_event(runtime, shown["id"], ("gate",))["gate"]
    assert shown["gate"]["gate"] == again["gate"] == "topics" and "FAKE ANSWER" in again["answer"]


def test_clarify_files_question():
    from agent.api.gates import ApiGates, gate_options

    request = {"gate": "clarify", "defaults": {"audience": "a", "screens": 5}, "missing": [],
               "files_question": {"files": {"a.pptx": "training", "b.pdf": "compliance"}, "separate": ["a.pptx"]}}
    assert [o["value"] for o in gate_options(request)] == ["1", "2"]
    assert ApiGates.resolve(request, {"action": "approve", "choice": "1"}) == {"accept": True, "files_choice": "1"}
    assert ApiGates.resolve(request, {"action": "approve"}) == {"accept": True, "files_choice": "2"}
    assert ApiGates.resolve(request, {"action": "text", "text": "x"}) == {"text": "x", "files_choice": "2"}
