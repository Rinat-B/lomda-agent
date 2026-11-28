r"""Rebuild report.md of a saved lesson from its conversation's checkpoint, without paid calls.

    .venv\Scripts\python -m evals.regenerate_report <checkpoints.sqlite> <thread id prefix> <out folder> [--points]

The state (lesson, findings, research, illustrations, usage) comes from the checkpoint and the
conversation store in the same SQLite file. With --points the source's key points are extracted
again (the current KEY_POINTS_PROMPT) and the coverage quotes are asked for; both run on the free
profile's small model (no cost). Nothing else is called.
"""

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    from dotenv import load_dotenv

    ROOT = Path(__file__).resolve().parent.parent
    load_dotenv(ROOT / ".env")
    os.environ["PROFILE"] = "free"  # only free models, whatever .env says

    from agent.config import configure_stdio
    from agent.graph import build_graph
    from agent.llm import reset_model_state
    from agent.nodes import _owner_chunks, extract_key_points, match_key_points, source_label
    from agent.persistence import ConversationStore, open_checkpointer
    from agent.report import build_report
    from agent.session import Session, UsageRecord

    configure_stdio()
    reset_model_state()
    parser = argparse.ArgumentParser()
    parser.add_argument("db", type=Path)
    parser.add_argument("thread")
    parser.add_argument("out", type=Path)
    parser.add_argument("--points", action="store_true")
    args = parser.parse_args()
    graph = build_graph(open_checkpointer(args.db))
    threads = {c.config["configurable"]["thread_id"] for c in graph.checkpointer.list(None)}
    thread = next(t for t in threads if t.startswith(args.thread))
    values = dict(graph.get_state({"configurable": {"thread_id": thread}}).values)
    session = Session()
    ConversationStore(args.db).restore(thread, session)
    records = list(session.usage)
    first_run = next((i for i, r in enumerate(records) if r.node == "classify_type"), 0)
    records = records[first_run - 1 if first_run else 0:]  # this lesson's run: from its scope_check
    if args.points:
        free_calls: list[UsageRecord] = []
        config = {"configurable": {"usage_recorder": lambda node, r: free_calls.append(r)}}
        points = extract_key_points(_owner_chunks(session.all_chunks()), config)
        if points:
            values["key_points"] = points
        values["coverage_matches"] = match_key_points(values["key_points"], values["lesson"], config)
        print(f"key points: {len(values['key_points'])}; extra free calls: {len(free_calls)}, "
              f"${sum(r.cost for r in free_calls):.4f}")
    minutes = None
    if values.get("lesson_started"):
        import json
        import sqlite3
        updated = sqlite3.connect(str(args.db)).execute(
            "select updated_at from conversations where thread_id = ?", (thread,)).fetchone()
        if updated:
            from datetime import datetime
            minutes = round((datetime.fromisoformat(updated[0]).timestamp() - values["lesson_started"]) / 60)
        _ = json
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text(build_report(values, records, source_label, minutes), encoding="utf-8")
    print(args.out / "report.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
