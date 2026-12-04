# Lomda Builder Agent

A command-line agent (and a desktop app over the same agent) that turns a content owner's source material (PowerPoint, Word, PDF,
text, Markdown) into a Hebrew interactive e-learning lesson ("lomda") that opens in any
browser, offline. A human approves every major stage. Built with LangGraph; every model call
goes through OpenRouter.

The agent talks to its user in Hebrew; code, docs and prompts are in English. The full
design and the decisions behind it are in [docs/SPEC.md](docs/SPEC.md) (Hebrew).

## בעברית: מה זה, איך מריצים, ומה המגבלות

**מה הסוכן עושה ולמי.** הסוכן מיועד לבעלי תוכן בארגון: ממוני בטיחות, יועצים משפטיים ומנהלי הדרכה. הוא הופך חומר מקור (מצגת, מסמך Word, PDF או טקסט) ללומדה אינטראקטיבית בעברית, שנפתחת בכל דפדפן גם בלי אינטרנט. אפשר גם לבנות לומדת הכשרה בלי קובץ, מעובדות מאומתות מהרשת. בכל שלב מרכזי בעל התוכן מאשר: מפת הנושאים, מבנה המסכים, והלומדה המלאה לפני השמירה.

**ארכיטקטורה בקצרה.**
- **גרף:** LangGraph, התרשים המלא מופיע למטה ב-"The graph".
- **השלבים:** סיווג הבקשה, סוג הלומדה, מחקר ברשת (בהכשרה), מפת נושאים, מבנה, כתיבה, המחשות, בדיקות ותיקון, ושמירה.
- **שלושה שערי HITL:** `interrupt` לכל שער. אפשר לאשר, לבקש שינוי, לשאול, לחזור אחורה או לבטל.
- **[Y/N] לפני פעולות רגישות:** הרצת קוד, כתיבת קבצים, חיפוש בתשלום וחריגה מתקרת העלות.
- **בודקים:** בדיקות בקוד ובדיקות של מודל: ביסוס במקור, עברית, שאלות, המחשות ותרשימים.
- **הרחבות:** MCP (שרת קריאת קבצים משלנו), RAG, חיפוש ברשת עם אימות ציטוט מול הדף, והרצת קוד (בדיקת ההמחשות בדפדפן). ניטור ב-LangSmith.

**הורדה והרצה.** כל הקבצים נמצאים ב-[Release v1.0.0](https://github.com/Rinat-B/lomda-agent/releases/tag/v1.0.0).
- **CLI:** מורידים את `agent.zip` ומחלצים, או מורידים את `agent.exe` לבד. מעתיקים את `.env.example` ל-`.env` ליד ה-exe, ושמים בו את המפתח. מריצים בטרמינל.
  - אם Windows SmartScreen עוצר את ההרצה: "More info" ואז "Run anyway". פירוט ב-[QUICKSTART.txt](QUICKSTART.txt).
- **Desktop:** מריצים את `LomdaBuilder-Setup.exe`. ההתקנה למשתמש הנוכחי, בלי הרשאות מנהל. בפתיחה הראשונה נכנסים ל"הגדרות" ומדביקים את מפתח OpenRouter.
- **מפתח OpenRouter:** כל משתמש צריך מפתח משלו מ-openrouter.ai.
  - פרופיל `free` (ברירת המחדל) לא עולה כסף על המודלים. רק חיפוש ברשת עולה, כ-$0.007 לחיפוש, ועד 12 חיפושים ללומדה.
  - `MAX_COST_USD` היא תקרת ההוצאה לריצה, וברירת המחדל שלה 1.5$. לפני חריגה הסוכן שואל [Y/N].
  - LangSmith הוא אופציונלי.

**פקודות ה-CLI.**
- `help` או `?`: מדריך קצר.
- `/add <נתיב>`: הוספת קובץ. גם נתיב שכתוב בתוך הודעה מזוהה.
- `/files`: הקבצים בשיחה.
- `/mcp` ו-`/mcp auth <שם>`: שרתי ה-MCP הפעילים, והזנת אוטנטיקציה בשורה מוסתרת.
- `/cost`: עלות ושימוש.
- `/summary [נתיב]`: ייצוא תקציר השיחה לקובץ טקסט.
- `/model`: החלפת פרופיל המודלים.
- `/resume`: המשך שיחה שנעצרה.
- `/new` ו-`/quit`: שיחה חדשה ויציאה.

דוגמת שיחה קצרה:

```text
> /add C:\docs\short_winter.pptx
> בנה לי לומדה מהמצגת
[INFO] Entering Node: scope_check — סיווג הבקשה
[INFO] Entering Node: classify_type — סוג הלומדה
לומדת הכשרה? [Y/N]: Y
...
[INFO] Entering Node: gate_topics — אישור מפת נושאים
לאשר את מפת הנושאים? [Y/N]: למה בחרת את הנושא השלישי?
...
[COST] קריאות=41 | ... | עלות=$0.084
```

**Evals.**
- **איך מריצים:** `python -m evals.compare_models`, `python -m evals.cost_eval` ו-`python -m evals.scope_eval`.
- **התוצאות:** כל eval נשמר ב-CSV נפרד: [compare_models.csv](evals/results/compare_models.csv), [cost_eval.csv](evals/results/cost_eval.csv) ו-[scope_eval.csv](evals/results/scope_eval.csv). טבלאות ומסקנות ב-[evals/results/README.md](evals/results/README.md).

| eval | תוצאה עיקרית |
| --- | --- |
| השוואת מודלים (שופט קבוע לפי [rubric](evals/rubric.md)) | Sonnet 5.5: ציון 5.0, $0.89 ללומדה. ernie חינמי: 4.62, $0. Gemini 3.8 Flash: 4.75, $0.26 |
| עלויות | לומדה שלמה: $0 בפועל בחינמי (תיאורטית $2.76), ו-$0.80 עם כותב Sonnet |
| שאלות מחוץ לתחום | refusal rate 100% בשני הפרופילים (10 שאלות), 0% סירובי שווא, 2/2 הזרקות נתפסו |

**דוגמאות** ב-[examples/](examples/):
- [holdout_training](examples/holdout_training/): הכשרה.
- [holdout_compliance](examples/holdout_compliance/): ציות.
- [internet_compliance](examples/internet_compliance/): מסמך אמיתי מהאינטרנט, גילוי דעת מ-gov.il.

בכל תיקייה יש `index.html` ו-`report.md`.

**צ'קליסט הדרישות (נספח 7):** [docs/REQUIREMENTS_CHECKLIST.md](docs/REQUIREMENTS_CHECKLIST.md).

### מגבלות ידועות
- **זמני ריצה ב-free:** בשעות עומס כל 429 גורם להמתנה ולמעבר למודל אחר, ולכן לומדה יכולה לקחת שעות במקום עשרות דקות. ריצה שנעצרה ממשיכים ב-`/resume` או ב"המשך שיחה".
- **בדיקות שלא רצות:** כשהמודלים החינמיים עמוסים, חלק מהבדיקות לא רצות. הדוח אומר את זה במפורש, ובדיקה כזו אף פעם לא נספרת כעוברת. למשל, הבדיקות ב-internet_compliance לא רצו, והלומדה נבדקה ידנית.
- **חיפוש ברשת עולה כסף** גם בפרופיל free: עד 12 חיפושים, כ-$0.08 ללומדה.
- **לומדה בלי קובץ:** ההיצמדות לנושא המבוקש, איחוד העובדות לנושאים ותעדוף מקורות ישראליים מבוססים על הנחיות למודל. הסימון "תחום שיפוט זר" והדיווח על היבטים שלא נמצאו מחושבים בקוד. ייתכן שמודל חינמי עדיין יחרוג מההנחיות. המפה מוצגת לאישור בשער 1, ושם אפשר לבקש שינוי.
- **הקראה קולית** לא נבנתה.

### מגבלות ידועות של ה-Desktop
- **קריאת קובץ נתקעת לפעמים:** קריאה דרך שרת ה-MCP מגיעה ל-timeout. בלוג מופיע "Attempted to exit cancel scope in a different task". גרירה חוזרת של הקובץ עובדת.
- **הודעה שלא נעלמת:** אחרי קריאה שנכשלה, ההודעה "מוסיף את <קובץ>..." נשארת על המסך עד הפעולה הבאה.
- **המתקין לא חתום,** ולכן SmartScreen עלול לעצור אותו: "More info" ואז "Run anyway".
- **שיחות מה-CLI או מגרסאות לפני rc5:** "המשך שיחה" מציג את הבקשות, כרטיסי השער והתשובות, אבל לא את שורות ההתקדמות.

## What it does

1. **Read**: `/add <file>` reads a source file through a local MCP server (`source-reader`)
   and scans it for prompt injection (`injection_guard`).
2. **Scope**: every message goes through `scope_check`: questions about the material are
   answered with RAG (BM25 with Hebrew-aware tokens, cited sources); requests to build a
   lesson start the lesson flow; anything else is politely refused.
3. **Plan**: lesson type (training or compliance, gate), web research (training only),
   topic map with learning objectives (gate 1), screen structure with a decision question per
   screen and two visual-motif candidates to choose from (gate 2).
4. **Write and review**: screens are written 3-4 at a time; checkers (code and model)
   look for ungrounded facts, Hebrew errors, questions with more than one right answer,
   recall questions, weak distractors, repeated facts, weak illustrations, decision diagrams
   (both ways against the source) and the logic of every interactive illustration (its
   thresholds, numbers, choices and feedback against the source);
   only the screens with findings are rewritten (at most 2 rounds), and each finding is
   checked again by the checker that found it. Coverage is measured against the source's key
   points.
5. **Approve and save**: gate 3 shows a summary and opens a browser preview; `[Y/N]` before
   writing `output/<name>/` with `index.html`, `lesson.js`, `lesson.json`, assets and a
   `report.md` for the content owner (coverage, open findings, sources, cost).

The player never shows the right answer after a wrong one; a learner who fails sees only
which questions were wrong and retries with alternate questions; a passing learner can
download a certificate made in the browser.

## The graph

```mermaid
flowchart TD
    START([start]) --> scope_check
    scope_check -->|question| answer --> END1([end])
    scope_check -->|out of scope / no files| END2([end])
    scope_check -->|build lesson| classify_type --> gate_type --> clarify
    scope_check -->|change the saved lesson| edit_lesson --> fix_screens
    clarify -->|training| research --> topic_map
    clarify -->|compliance| topic_map
    topic_map --> gate_topics
    gate_topics -->|change| topic_map
    gate_topics -->|question| gate_topics
    gate_topics -->|approve| plan_structure --> gate_structure
    gate_structure -->|change| plan_structure
    gate_structure -->|question| gate_structure
    gate_structure -->|approve| write_lesson
    write_lesson -->|next group| write_lesson
    write_lesson -->|all written| build_illustrations --> browser_check --> assemble_lesson --> evaluator
    evaluator -->|open findings, round < 2, fits the budget| fix_screens --> assemble_lesson
    evaluator -->|done| gate_review
    gate_review -->|owner's change| fix_screens
    gate_review -->|question| gate_review
    gate_review -->|approve| write_files --> END3([end])
```

`injection_guard` runs at `/add`, outside the graph. Every gate pauses the graph with
`interrupt()`; the state is saved in `data/checkpoints.sqlite` after every node, so `/resume`
continues a conversation that stopped at a gate, at the cost cap, or in the middle of a node
(Ctrl+C, a closed window). The CLI prints `[INFO] Entering Node: <name>` for every node.

**Spending cap.** The paid nodes (research, topic_map, plan_structure, write_lesson,
build_illustrations, evaluator, fix_screens) are wrapped by a cost check: before one starts, if
the run's cost so far plus the node's estimate would cross `MAX_COST_USD` (default 1.5), the
agent asks `[Y/N]` and shows the cost so far and an estimate for the rest. `Y` raises the cap
for this run; `N` finishes in order (no more fix rounds or paid checks, the lesson is kept and
saved after gate 3, and `report.md` says the run stopped at the cap) or, before the lesson is
written, pauses the run for `/resume`. While nodes run, Windows is kept awake.

## Extensions

| Extension | Status |
| --- | --- |
| **MCP**: `source-reader` server (stdio, FastMCP) for pptx, docx, pdf, txt, md; `/mcp`, `/mcp auth` | built |
| **RAG**: BM25 over the source chunks, Hebrew prefixes and niqqud handled, answers cite slide/page | built |
| **Web search**: training lessons only; OpenRouter's web plugin (Exa, 3 results, at most 12 searches a lesson); every fact needs a quote that the agent finds on the downloaded page (HTML, PDF, or the page rendered in Edge); official sources only (`agent/assets/web_sources.json`); unverified facts go to the owner at gate 2 | built |
| **Code execution**: one writer call per interactive illustration builds a self-contained HTML page, cleaned in code (no network, no eval), then, after `[Y/N]`, checked in the installed Edge at 390 and 1280 px (loads, no console errors, no sideways scroll, Tab reaches every control, using the controls changes the text the learner reads, read after animations end, no state shown as a pressed button); the player runs it in `<iframe sandbox="allow-scripts">`. A model check then compares the page's logic with the source, and a finding rebuilds the page | built |

## Install and run

### From source (Windows, Python 3.12)

```powershell
git clone https://github.com/Rinat-B/lomda-agent.git
cd lomda-agent
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # then put your OpenRouter key in .env
.venv\Scripts\python -m agent.cli
```

### From the exe

Download `agent.zip` from the [latest release](https://github.com/Rinat-B/lomda-agent/releases/latest)
(direct link: `releases/latest/download/agent.zip`) and extract it. It holds `agent.exe`,
`.env.example` and [QUICKSTART.txt](QUICKSTART.txt) (Hebrew and English): how to get past the
Edge download warning ("Keep anyway") and Windows SmartScreen ("More info" -> "Run anyway"),
where the key goes, and the free-profile limits. Copy `.env.example` to `.env` next to the exe
(or let it ask for the key in a hidden prompt) and run it in a terminal. `agent.exe` alone is
attached to the Release too. `data/`, `logs/` and `output/` are created next to the exe. Build it yourself
with `powershell -ExecutionPolicy Bypass -File scripts\build.ps1`.

### The desktop app (track B)

The same agent and the same code, with a window: `LomdaBuilder-Setup.exe` from the
[latest release](https://github.com/Rinat-B/lomda-agent/releases/latest) installs it for the current user (no admin
rights). The installer is not signed, so Windows SmartScreen may stop it: "More info" -> "Run anyway". On first run
open **Settings** (הגדרות) and paste your OpenRouter key; it is saved on this computer only
(`%APPDATA%\com.lomda.desktop\settings.json`) and passed to the agent as `OPENROUTER_API_KEY`.

What is different from the CLI: files are dragged onto the window; each gate is a card with Approve, Change,
Back and Ask; running code, writing files and the cost cap ask in a dialog with Yes / No; the gate-3 preview
and the saved lesson open inside the app; a side panel shows the MCP servers (with a credentials field when one
needs it), the cost by step and by model, and the model profile; "Create conversation summary" downloads the
`/summary` file. Underneath it is `agent.exe --serve` (a local FastAPI server, `agent/api/`) that runs the CLI's own
run path, started and stopped by the Tauri window. Details and development: [desktop/README.md](desktop/README.md).

| Topic map gate | Review gate with the lesson preview |
| --- | --- |
| ![Gate 1 card](evals/results/desktop/04_topics_gate.png) | ![Gate 3 card with the preview](evals/results/desktop/10_review_gate_preview.png) |
| **Writing files: a Yes / No dialog** | **Saved lesson, cost by step** |
| ![HITL dialog](evals/results/desktop/11_hitl_write_files.png) | ![Saved lesson and cost](evals/results/desktop/12_saved_and_cost.png) |

The screenshots were taken in Edge against `agent.cli --serve --fake-llm` (the test fake model, no cost); all 19
are in [evals/results/desktop/](evals/results/desktop/).

### Example

```text
> /add C:\docs\short_winter.pptx
> build me a lesson from the presentation      (in Hebrew)
[INFO] Entering Node: scope_check
[INFO] Entering Node: classify_type
...
```

## CLI commands

| Command | What it does |
| --- | --- |
| `help` / `?` | short guide: what the agent does, the commands, an example |
| `/add <path>` | add a source file (a path inside a message is detected too) |
| `/files` | the files in this conversation |
| `/mcp`, `/mcp auth <name>` | the MCP servers and their tools; enter credentials in a hidden prompt |
| `/cost` | calls, tokens and cost so far, by node and model (also printed after every task) |
| `/summary [path]` | save a summary of the conversation (files, requests and outcomes, cost) to a text file, after `[Y/N]`; complete after `/resume` too |
| `/model [free\|balanced]` | the profile and the models of each role; switch the profile after an explanation of the cost and `[Y/N]`, also mid-run at a gate |
| `/resume` | continue a conversation that stopped at a gate, at the cost cap, or inside a node |
| `/new`, `/quit` | new conversation, exit |
| `agent.exe --check-browser` | check that the illustration browser test can run on this machine (installed Edge) |

At a gate: `Y` approves, `N` + comment asks for a change, and free text is classified by a small
model as approve, change, question (answered from the item, the agent's reasons, the run's state and
the source), back (to the topics or the structure: the agent says what will run again and asks
`[Y/N]`, then forks the thread from that gate's checkpoint), status (where we are, what is done and
left, calls and cost) or cancel (after `[Y/N]` the conversation stays at the gate for `/resume`).
`/cost`, `/summary`, `/help`, `/model`, `/files` and `/add` typed at a gate run there and the gate asks
again. `exit` pauses at the gate.

**Talking to the agent.** The request's own requirements are kept and honoured ("a lesson of 5
screens for new drivers" gives 5 screens; a request that cannot be met, such as fewer screens than
topics, is said at gate 2 with an alternative). When the audience or the length is missing, one
question with defaults comes first; thin material gets a suggestion (a wider web search or another
file). After a lesson was saved, the next message can change it ("on screen 4 replace the
question"): only that screen is rewritten and checked, and a new version is saved.

## Profiles and keys

| Setting (`.env`) | Required | Meaning |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | yes | every model call goes through OpenRouter |
| `PROFILE` | no | `free` (default) or `balanced` (paid models); see `agent/models.yaml` |
| `LANGSMITH_API_KEY`, `LANGSMITH_TRACING`, `LANGSMITH_PROJECT` | no | tracing; without a key the agent runs and says tracing is off |
| `HEBREW_BIDI` | no | Hebrew order in the terminal: `auto` (default), `on`, `off` |
| `MAX_COST_USD` | no | the spending cap of one run in USD (default 1.5, `max_cost_usd` in `agent/models.yaml`); crossing it asks `[Y/N]` |

Each role (`writer`, `checker`, `small`) has 2-3 fallback models per profile. A 429 or error
moves to the next model; a 503 or timeout skips the model for the session; a 402 in
`balanced` switches the session to `free`. Checkers prefer a model family other than the
writer's.

**Free-model limits.** OpenRouter allows 50 free-model requests a day on an account without
credit, and 1000 a day after a one-time $10 credit purchase. A short lesson (5 slides, 5-8
screens) takes about 40-60 model calls and 40-60 minutes on the free models (with web research,
the motif, 2-3 illustrations and their logic check), so without credit you can build about one
lesson a day. Web searches cost
money even with free models (about $0.007 each). Free models also hit rate limits (429) at busy
hours; the agent waits and falls back, and a check that could not run is reported, never
counted as passed.

**Long runs at busy hours (free profile).** When the free models are busy, every 429 means a
wait and a fallback, so a run can take hours instead of tens of minutes: the 8-screen compliance
lesson from a gov.il document took 225 minutes (from loading the file to saving) on 29.11.2026 for
19 calls, and its model checks all hit 429 at the end (see
[evals/results/README.md](evals/results/README.md#real-document-from-the-web)). Run free lessons
outside the busy evening hours, add credit for the 1000-a-day limit, or use `balanced` for a lesson
you need now. A run that stops can be continued with `/resume`.

## Evals

Three evals plus an acceptance test for the checkers, all in [evals/](evals/); results and how
to run them: [evals/results/README.md](evals/results/README.md).

- `compare_models.py`: the same lesson by different writer models, scored by one fixed judge
  ([rubric](evals/rubric.md)), plus a one-prompt baseline without the agent
- `cost_eval.py`: cost per task, actual and theoretical (free models priced at the paid
  equivalent)
- `scope_eval.py`: out-of-scope refusals, false refusals and hidden injections
- `tests/test_checkers_acceptance.py` (`pytest -m slow`): the checkers on lessons with known
  problems

`evals/run_agent.py` runs the whole graph without a keyboard (scripted gate answers), which
all the agent evals use.

## Tests

```powershell
.venv\Scripts\python -m pytest -q          # unit tests, no model calls (~30 s)
.venv\Scripts\python -m pytest -m slow     # real models: checker acceptance
```

`tests/test_player_browser.py` drives the player in the installed Edge with Playwright and is
skipped when Edge is missing.

## Repository layout

```text
agent/
  cli.py, commands.py, gates.py, console.py   CLI, commands, gate prompts, Hebrew display
  graph.py, nodes.py                           LangGraph workflow and nodes
  writer.py, structure.py, topics.py           writing, structure and topic-map prompts/parsing
  checkers.py, evaluation.py, report.py        checkers, review loop, report.md
  illustration_logic.py, diagram_check.py      illustration logic and diagram-vs-source checkers
  research.py, illustrations.py                web research; illustrations, cleaner, browser check
  motif.py, svg_clean.py                       motif candidates from Lucide icons; SVG cleaner
  cost_cap.py, keep_awake.py, summary.py       MAX_COST_USD gate; no sleep while running; /summary
  llm.py, models.yaml, errors.py               OpenRouter calls, models per role/profile, errors
  guards.py, tools.py, mcp_client.py           injection guard, RAG, MCP client
  mcp_servers/source_reader.py                 the MCP server
  lesson_schema.py, lesson_export.py           lesson.json schema and export
  api/                                         agent.exe --serve: FastAPI sidecar for the desktop app (SSE, gates as cards)
  assets/                                      lesson.schema.json, player/, Hebrew messages, lucide/ (icons, ISC)
evals/                                         eval scripts, rubric, fixtures, results/
tests/                                         unit tests (pytest)
desktop/                                       the desktop app: ui/ (React, Vite), src-tauri/ (Tauri shell), README.md
examples/sample_lesson/                        a small hand-made lesson for the player
docs/SPEC.md                                   the specification (Hebrew)
docs/agent_audit.md                            audit of the conversation abilities, and what was closed (Hebrew)
docs/dev_log/                                  development decision logs per day (Hebrew); logs/ holds run logs only (not in git)
scripts/build.ps1                              PyInstaller build of agent.exe
manifest.json                                  project manifest
.github/workflows/release.yml                  for a v* tag: agent.exe, agent.zip and the desktop installer on the Release
QUICKSTART.txt                                 download, first run, key and limits (Hebrew and English)
```

## Known limitations

See the Hebrew section at the top ("מגבלות ידועות" and "מגבלות ידועות של ה-Desktop"): long free runs at busy
hours, checks that do not run when the free models are busy (reported, never counted as passed), web searches
that cost money on the free profile, a desktop file read that sometimes times out (dropping the file again
works), and optional narration that is not built.
