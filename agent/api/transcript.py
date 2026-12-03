"""The desktop conversation as it was shown, kept per conversation for "resume conversation".

Every event the chat shows (the owner's messages, the agent's lines and answers, node and progress
lines, gate cards, costs, saved lessons) is appended to data/transcripts/<thread_id>.jsonl as it is
emitted. On resume the desktop app plays the file back, in order, before the gate asks again, so the
owner sees the whole conversation and not only their own messages. Conversations that have no
transcript (started in the CLI, or before this file existed) are rebuilt from the checkpoints
(agent/replay.py): the requests, the gate cards and the answers, without the progress lines.
"""

import json
import threading
from pathlib import Path

SHOWN = ("user", "line", "info", "markdown", "error", "node", "cost_line", "gate", "lesson_saved")
FOLDER = "transcripts"
# A run that was paused may still be writing while a resume reads the file.
_LOCK = threading.Lock()


def transcript_path(thread_id: str) -> Path:
    from agent.persistence import data_dir

    return data_dir() / FOLDER / f"{thread_id}.jsonl"


def record(thread_id: str, event: dict) -> None:
    """Append one shown event (not one played back from history). Never raises: the chat goes on."""
    if not thread_id or event.get("type") not in SHOWN or event.get("history"):
        return
    data = {k: v for k, v in event.items() if k not in ("id", "time")}
    if data["type"] == "gate":
        data["gate"] = {**data["gate"], "preview_url": None}  # the preview folder is rewritten each time
    try:
        path = transcript_path(thread_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass


def load(thread_id: str) -> list[dict]:
    path = transcript_path(thread_id)
    if not path.exists():
        return []
    events = []
    with _LOCK:
        raw = path.read_bytes()
    # A line cut short by a crash is not valid JSON and is skipped, so a cut character must not fail.
    for line in raw.decode("utf-8", errors="replace").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events
