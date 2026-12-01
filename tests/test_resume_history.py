"""/resume in the CLI: the list waits for a choice ('/resume N', or a bare number as the next line), and
the resumed conversation shows its history from the checkpoints (the request, the owner's answers at the
gates, the agent's answers) before its gate asks again."""

from agent import cli
from agent.commands import CommandHandler
from agent.graph import build_graph
from agent.messages import msg
from agent.persistence import ConversationStore, open_checkpointer
from agent.session import Session
from tests.test_conversation_scenarios import new_session, world  # noqa: F401 - the world fixture
from tests.test_navigation import script

QUESTION = "למה הנושא הראשון?"


def paused_conversation(tmp):
    db = tmp / "conv.sqlite"
    session, graph, store = new_session(), build_graph(open_checkpointer(db)), ConversationStore(db)
    store.save(session)
    cli.run_question("build", session, graph, ask_fn=script({"topics": [QUESTION, "עזוב, לא צריך עכשיו"],
                                                             "cancel": ["Y"]}), store=store)
    return db


def handler_for(db, lines):
    out: list[str] = []
    graph, store, session = build_graph(open_checkpointer(db)), ConversationStore(db), Session()
    handler = CommandHandler(session, store=store, graph=graph, ask_line=lambda _p: lines.pop(0) if lines else "",
                             out=lambda text, **_k: out.append(text))
    return handler, out


def test_resume_n_shows_the_history(world, output):
    model, tmp = world
    handler, out = handler_for(paused_conversation(tmp), [])
    assert handler.handle("/resume 1").resume
    shown = "\n".join(out)
    assert msg("history.title") in shown
    assert msg("history.you", text="build") in shown
    assert msg("history.you_at", gate=msg("gate.names.topics"), text=QUESTION) in shown
    assert "FAKE ANSWER" in shown  # the agent's answer at the gate
    assert any(h.get("kind") == "gate_reply" for h in handler.session.history)


def test_a_bare_number_after_the_list(world, output):
    model, tmp = world
    handler, out = handler_for(paused_conversation(tmp), [""])  # Enter at the list's prompt
    assert not handler.handle("/resume").resume
    assert msg("resume.pick") in out and handler.resume_listed
    assert handler.handle("1").resume
    assert not handler.resume_listed
