r"""Rebuild a saved lesson as an example after later fixes, from its conversation's checkpoint, at no cost.

    .venv\Scripts\python -m evals.rebuild_example <checkpoints.sqlite> <thread id prefix> <lesson folder> <out folder> [--recheck]

What it does to the saved state:
  - the list intros: a paragraph of 4 words or more right before a list gets its colon in code
    (colon_list_intros, as assemble_lesson does now); the list_intro findings it resolves are marked fixed;
  - with --recheck, the model checks run again on the free profile only (the checks that failed in the
    original run, e.g. all models busy with 429), and their findings and failures replace the old ones.
    Nothing is rewritten: the new findings stay open and report.md lists them;
  - the lesson is exported again (the built illustrations come from the state), and report.md is built
    with the current report code (Hebrew notes, the checks-not-run warning, the same-family note).
"""

import argparse
import json
import os
import sys
from pathlib import Path


def main() -> int:
    from dotenv import load_dotenv

    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env")
    os.environ["PROFILE"] = "free"  # only free models, whatever .env says

    from agent.checkers import CODE_CHECKS, check_list_intros, colon_list_intros
    from agent.config import configure_stdio
    from agent.graph import build_graph
    from agent.lesson_export import export_lesson
    from agent.llm import reset_model_state
    from agent.nodes import _checker_call, source_label
    from agent.persistence import ConversationStore, open_checkpointer
    from agent.report import build_report
    from agent.session import Session, UsageRecord

    configure_stdio()
    reset_model_state()
    parser = argparse.ArgumentParser()
    parser.add_argument("db", type=Path)
    parser.add_argument("thread")
    parser.add_argument("lesson_folder", type=Path, help="the saved lesson (its assets are copied)")
    parser.add_argument("out", type=Path)
    parser.add_argument("--recheck", action="store_true", help="run the model checks again (free models)")
    args = parser.parse_args()

    graph = build_graph(open_checkpointer(args.db))
    threads = {c.config["configurable"]["thread_id"] for c in graph.checkpointer.list(None)}
    thread = next(t for t in threads if t.startswith(args.thread))
    values = dict(graph.get_state({"configurable": {"thread_id": thread}}).values)
    session = Session()
    ConversationStore(args.db).restore(thread, session)
    records = list(session.usage)
    first_run = next((i for i, r in enumerate(records) if r.node == "classify_type"), 0)
    records = records[first_run - 1 if first_run else 0:]

    # A4: the colon after a list intro, in code
    lesson = dict(values["lesson"])
    lesson["screens"], fixed = colon_list_intros(lesson["screens"])
    still = {f.screen for f in check_list_intros(lesson)}
    findings = []
    for f in values.get("findings") or []:
        if f["check"] == "list_intro" and f["status"] == "open" and f.get("screen") not in still:
            f = {**f, "status": "fixed", "fixed_round": "code"}
        findings.append(f)
    print(f"list intros fixed in code: {fixed}")

    review = dict(values.get("review") or {})
    # The old free rule (no checker of the writer's family, so "not independent, did not run") was replaced
    # by the same-family fallback on 29.11; the checks that failed are still listed as not run.
    review.pop("no_independent", None)
    if args.recheck:
        from agent.evaluation import finding_dict
        from agent.illustration_logic import run_logic_checks
        from agent.checkers import run_checkers

        free_calls: list[UsageRecord] = []
        config = {"configurable": {"usage_recorder": lambda node, r: free_calls.append(r)}}
        state = {**values, "lesson": lesson}
        review = {k: v for k, v in review.items() if k not in ("failed", "same_family", "no_independent")}
        call = _checker_call(config, state, review)
        chunks = session.all_chunks()
        result = run_checkers(lesson, chunks, call=call, code=False, workers=2)  # free: per-minute limits
        model_findings = [f for f in result.findings if f.check not in CODE_CHECKS]
        failed = dict(result.failed)
        pages = values.get("illustrations") or {}
        logic = []
        if pages:
            logic, logic_failed, _ = run_logic_checks(lesson, pages, chunks, call, workers=1)
            failed.update(logic_failed)
        start = len(findings)
        findings += [finding_dict(f, f"F{start + i}", 0) for i, f in enumerate(model_findings + list(logic), 1)]
        review["failed"] = failed
        records += free_calls
        print(f"recheck: {len(model_findings) + len(logic)} findings, failed: {sorted(failed) or 'none'}; "
              f"{len(free_calls)} free calls, ${sum(r.cost for r in free_calls):.4f}")

    values.update(lesson=lesson, findings=findings, review=review)
    args.out.mkdir(parents=True, exist_ok=True)
    export_lesson(lesson, args.out, source_dir=args.lesson_folder, placeholders=True,
                  illustrations=values.get("illustrations"))
    (args.out / "lesson.json").write_text(json.dumps(lesson, ensure_ascii=False, indent=1), encoding="utf-8")
    minutes = None
    if values.get("lesson_started"):
        import sqlite3
        from datetime import datetime

        updated = sqlite3.connect(str(args.db)).execute(
            "select updated_at from conversations where thread_id = ?", (thread,)).fetchone()
        if updated:
            minutes = round((datetime.fromisoformat(updated[0]).timestamp() - values["lesson_started"]) / 60)
    (args.out / "report.md").write_text(build_report(values, records, source_label, minutes), encoding="utf-8")
    print(args.out / "report.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
