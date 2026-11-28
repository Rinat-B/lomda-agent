"""Where .env is looked for (the current folder, then next to agent.exe) and where /resume looks."""

import os
from pathlib import Path

from agent import config
from agent.messages import msg


def test_env_in_the_current_folder_is_found_and_wins(tmp_path, monkeypatch):
    here, beside = tmp_path / "here", tmp_path / "beside"
    here.mkdir()
    beside.mkdir()
    (here / ".env").write_text("LOMDA_TEST_VALUE=here\n", encoding="utf-8")
    (beside / ".env").write_text("LOMDA_TEST_VALUE=beside\nLOMDA_TEST_OTHER=beside\n", encoding="utf-8")
    monkeypatch.chdir(here)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config.sys, "executable", str(beside / "agent.exe"))
    monkeypatch.delenv("LOMDA_TEST_VALUE", raising=False)
    monkeypatch.delenv("LOMDA_TEST_OTHER", raising=False)
    config.load_env()
    assert os.environ["LOMDA_TEST_VALUE"] == "here" and os.environ["LOMDA_TEST_OTHER"] == "beside"
    assert config.ENV_SEARCHED == [(here / ".env").resolve(), (beside / ".env").resolve()]


def test_a_missing_key_says_where_it_looked(tmp_path, monkeypatch, output):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config.sys, "executable", str(tmp_path / "agent.exe"))
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    config.load_env()
    monkeypatch.setattr(config, "read_secret", lambda prompt: "")
    assert not config.ensure_openrouter_key()
    assert str((tmp_path / ".env").resolve()) in output() and msg("cli.env_none_found") in output()


def test_resume_says_where_conversations_are_kept(tmp_path, monkeypatch):
    from agent.commands import CommandHandler
    from agent.graph import build_graph
    from agent.persistence import ConversationStore, open_checkpointer
    from agent.session import Session
    import agent.persistence as persistence

    db = tmp_path / "checkpoints.sqlite"
    monkeypatch.setattr(persistence, "db_path", lambda: db)
    said: list[str] = []
    handler = CommandHandler(Session(), out=lambda text, **k: said.append(text), out_path=lambda text, **k: said.append(text),
                             store=ConversationStore(db), graph=build_graph(open_checkpointer(db)))
    handler.handle("/resume")
    assert msg("resume.where") in said and str(db) in said
