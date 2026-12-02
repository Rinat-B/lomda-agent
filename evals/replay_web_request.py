r"""Finding 12(e): the owner's web request at gate 1, replayed on a copy of the desktop app's conversation
with the real (free) models, through the desktop API's runtime.

    .venv\Scripts\python -m evals.replay_web_request <copy of checkpoints.sqlite> <thread id> [--answer Y|N]

The copy is used as the data folder's database (the installed app's files are never opened for writing).
The conversation is resumed; at gate 1 the request is sent through the change box (as on 2.12); the
[Y/N] proposal is answered; the gate's next card (the change note and the sources of the map) is saved to
evals/results/web_request_replay.md, and the run pauses there.
"""

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
REQUEST = "אני רוצה גם מידע עדכני מהאינטרנט על אבטחת מידע בעמותות"
WAIT_SECONDS = 1800


def next_event(runtime, after: int, types: tuple[str, ...], seen: list[dict]) -> dict:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        for event in runtime.bus.wait(after, 1.0):
            after = event["id"]
            seen.append(event)
            if event["type"] in types:
                return event
    raise TimeoutError(f"no {types} event")


def main() -> int:
    from agent.config import configure_stdio, load_env

    configure_stdio()
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("db")
    parser.add_argument("thread")
    parser.add_argument("--answer", default="Y")
    args = parser.parse_args()

    import agent.persistence as persistence

    folder = Path(tempfile.mkdtemp(prefix="replay_"))
    for suffix in ("", "-wal", "-shm"):
        source = Path(args.db + suffix)
        if source.exists():
            shutil.copy(source, folder / f"{persistence.DB_FILE_NAME}{suffix}")
    persistence.data_dir = lambda: folder  # the copy, never the app's own folder

    from agent.api.server import build_runtime

    runtime = build_runtime()
    seen: list[dict] = []
    started = time.monotonic()
    usage_before = len(runtime.session.usage)
    assert runtime.resume(args.thread), "the conversation is not in /resume"
    gate = next_event(runtime, 0, ("gate",), seen)
    assert gate["gate"]["gate"] == "topics", gate["gate"]["gate"]
    runtime.gates.answer(gate["gate"]["id"], {"action": "change", "text": REQUEST})
    proposal = next_event(runtime, gate["id"], ("gate",), seen)
    offered = proposal["gate"]["kind"] == "confirm"
    after = proposal["id"]
    card = proposal["gate"]
    if offered:
        runtime.gates.answer(card["id"], {"action": "yes" if args.answer.upper() == "Y" else "no"})
        nxt = next_event(runtime, after, ("gate",), seen)
        card = nxt["gate"]
    runtime.gates.answer(card["id"], {"action": "pause"})
    runtime.wait_idle(120)
    state = runtime.graph.get_state({"configurable": {"thread_id": args.thread}}).values
    facts = state.get("web_facts") or []
    web_sources = [s for t in state.get("topic_map") or [] for s in t.get("sources") or [] if s.get("url")]
    usage = runtime.session.usage[usage_before:]
    lines = [
        "# Finding 12(e): the web request at gate 1, replayed with the real models", "",
        f"Conversation `{args.thread[:8]}` (data privacy ngo.pdf), a copy of the desktop app's database, "
        f"{time.strftime('%d.%m.%Y %H:%M')}. Request sent through the change box: \"{REQUEST}\".", "",
        f"- Lesson type in the conversation: {state.get('lesson_type')}",
        f"- [Y/N] proposal shown: {'yes' if offered else 'no'}" + (f" ({proposal['gate']['markdown']})" if offered else ""),
        f"- Answer: {args.answer.upper()}",
        f"- Searches in this conversation so far: {(state.get('research') or {}).get('searches', 0)}",
        f"- Web facts: {len(facts)} ({sum(f['status'] == 'verified' for f in facts)} verified, "
        f"{sum(f['status'] == 'unverified' for f in facts)} unverified, {sum(f['status'] == 'rejected' for f in facts)} rejected)",
        f"- Web sources on the map: {len(web_sources)}",
        f"- Change note at the gate: {card.get('change_note') or '(none)'}",
        f"- Model calls: {len(usage)}, cost ${sum(r.cost for r in usage):.4f}, "
        f"{round(time.monotonic() - started)} s", "",
        "## Web facts", ""]
    lines += [f"- {f['id']} {f['status']} ({f.get('site')}): {f['fact']}"
              + (f" | {f.get('reason')}" if f.get("reason") else "") for f in facts] or ["- none"]
    lines += ["", "## Progress lines the owner saw", ""]
    lines += [f"- {e.get('label') or e.get('text')}" for e in seen if e["type"] in ("node", "info")]
    lines += ["", "## Topics after the request", ""]
    lines += [f"- {t['name']}: " + ", ".join(json.dumps(s, ensure_ascii=False) for s in t["sources"])
              for t in state.get("topic_map") or []]
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "web_request_replay.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
