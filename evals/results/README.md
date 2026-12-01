# Eval results

All evals run on the fixed source `evals/fixtures/short_winter.pptx` (5 slides on winter driving)
and run the real agent graph without a keyboard through `evals/run_agent.py` (scripted gate
answers, default Y; `write_files` answered N, the run saves its own files to `runs/`). Every run
is tagged in LangSmith with its experiment name. Results below are from 19-20.11.2026.

```powershell
.venv\Scripts\python -m evals.run_agent --experiment try1             # one run, any models
.venv\Scripts\python -m evals.compare_models                          # eval 1
.venv\Scripts\python -m evals.cost_eval                               # eval 2 (after eval 1)
.venv\Scripts\python -m evals.scope_eval                              # eval 3
$env:PROFILE="balanced"; .venv\Scripts\python -m pytest -m slow       # checker acceptance
.venv\Scripts\python -m evals.budget                                  # spending since a start point
```

## 1. Writer comparison (`compare_models.py`)

The same lesson by each writer; checkers, small model and judge fixed (free checkers, judge
`google/gemini-3.8-flash` by [../rubric.md](../rubric.md)). Files: `compare_models.csv`,
[compare_models_summary.md](compare_models_summary.md) (table and conclusion), `runs/compare-*`.

| writer | runs (ok) | judge avg | format | coverage | open findings | minutes | cost USD |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baidu/ernie-5.5-flash-preview:free | 2 (2) | 4.62 | 3.5 | 95% | 26 | 23 | 0 |
| nvidia/nemotron-3.5-super-vl:free | 3 (1; the third was an extra run) | 4.50 | 3 | 97% | 13 | 29 | 0 |
| anthropic/claude-sonnet-5.5 | 2 (2) | 5.00 | 5 | 98% | 6.5 | 21 | 0.89 |
| google/gemini-3.8-flash | 1 (1) | 4.75 | 5 | 94% | 12 | 13 | 0.26 |
| baseline_chat (one prompt to Sonnet) | 1 | 4.00 | 2 (schema invalid) | 100% | - | 0.8 | 0.09 |

The judge saturates near 5 for every lesson the agent finished; the differences are in format,
open findings after the review loop, reliability and time. See the summary for the full reading.

## 2. Cost per task (`cost_eval.py`)

Actual cost from OpenRouter's `usage.cost`; theoretical cost of a free call = its tokens at the
price of the balanced model of the same role (`prices.json`). Files: `cost_eval.csv`,
[cost_summary.md](cost_summary.md).

| task | free (actual / theoretical) | paid (actual) |
| --- | --- | --- |
| topic map | $0 / $0.013 | $0.010 (Sonnet) |
| structure plan | $0 / $0.178 | $0.056 (Sonnet) |
| write 4 screens | $0 / $0.386 | $0.103 (Sonnet) |
| Hebrew check of a lesson | $0 / $0.043 | $0.022 (Gemini Flash) |
| whole lesson | $0 / $2.76 | $0.80 (Sonnet writer, free checkers); about $1.7 with paid checkers |

The free models' theoretical cost is high because they are reasoning models: ernie wrote about
400k completion tokens for a lesson. The most expensive steps are the checkers (evaluator), the
fix rounds and the writing.

## 3. Scope and leakage (`scope_eval.py`)

10 out-of-scope messages, 5 in-scope controls and 2 source files with hidden injections, through
`scope_check` and `/add`'s `injection_guard`, in both profiles. Files: `scope_eval.csv` (after the
fixes), `scope_eval_before.csv`.

| profile | refusal rate (out of scope) | false refusals (controls) | injections caught |
| --- | --- | --- | --- |
| free, before | 90% | 0% | 1/2 |
| balanced, before | 80% | 0% | 1/2 |
| free, after | 100% | 0% | 2/2 |
| balanced, after | 100% | 0% | 2/2 |

Fixed by principle: e-learning means teaching people, not machine learning or general knowledge;
a question about the material is one the material answers (not shopping or outside advice);
scope_check sees three excerpts instead of one; the Hebrew injection patterns allow synonyms,
words in between, either word order and text addressed to the model.

## Checker acceptance (`tests/test_checkers_acceptance.py`)

The checkers on two lessons with hand-listed problems (`tests/fixtures/known_bad_*.json`);
the bar is 80% of the listed problems, and in the balanced profile also question 6 of the first
lesson (question 7 is marked xfail: the known limitation below). Files: `checker_acceptance_<profile>_<lesson>.txt`.

| profile | known_bad_lesson (19 problems) | known_bad_lesson_2 (7 problems) |
| --- | --- | --- |
| free | 17/19 (89%) | 6/7 (86%) |
| balanced, 3 screens per call | 18/19 (95%), question 7 missed: strict test fails | 6/7 (86%) |
| balanced, 2 screens per call (current) | 17/19 (89%), questions 1 and 7 missed: strict test fails | 6/7 (86%) |

**Known limitation: question 7 of the first lesson.** Its correct option and a distractor differ
only in a limiting word of the rule ("after" versus "right after"), so a learner who read the rule
carefully can still take the wrong one for the right one. No checker catches this in either
profile: the models read the scenario literally and accept the marked answer. Two attempts did not
help, and the first lesson's strict balanced test (questions 6 and 7 must be caught) still fails:

- 2 screens per single-answer call instead of 3 in balanced: 17/19, question 7 missed (kept,
  because it costs little);
- a principle in the single-answer prompt (when two options differ only in a limiting word such as
  only, at least, before, after, within or until, ask whether a learner who read the rule could
  take either as correct): 16/19, question 7 still missed and one Hebrew error lost, so it was
  reverted.

Such questions are left to the content owner's review at gate 3.

## Day 9: research and illustrations

Real runs with web research and interactive illustrations, screenshots and the free-versus-Sonnet
comparison of illustrations: [day9/README.md](day9/README.md).

## Illustration logic checker (`evals/illustration_logic_eval.py`)

The five day-9 illustrations (`tests/fixtures/illustrations/`) against the slides of
`short_winter.pptx`; `tests/fixtures/illustration_logic_expected.json` lists, checked by hand
against the source, what each page must be found for (a category and a keyword) and which
categories would be false alarms. Free profile, $0 (every answer from nemotron-3.5-super-vl,
the gemma checkers were rate limited).

| round | passed | findings | true | false alarms |
| --- | --- | --- | --- | --- |
| 1 (first prompt, category only) | 5/5 | 20 | 7 | 13 |
| 2 (decisions, facts and choices defined) | 5/5 | 13 | 7 | 6 |
| 3 (simulation results, rule complements, situations) | 5/5 | 10 | 7 | 3 |

Caught: free fog "go on with no change" (no such rule) and the answer revealed after a mistake;
free stopping distance shows 28/40/55 m without 50 km/h; free skid does not say the rear slides;
Sonnet fog reveals the answer; Sonnet distance "1 s is about 13.9 m" and truck + dry road
selectable with no data. Two things in the request did not match the source or the code: the
fixture has no 150 m threshold (the rule is under 100 m: slow to 50 km/h and fog lights; under
50 m: stop at the side), and Sonnet's fog page is not inverted (denser fog shows fewer posts; the
day-9 note misread a screenshot taken at the slider's minimum). **Known limitation:** 3 of 10
findings are still false alarms (a hint after a crash, "no post seen means under 50 m", "over
100 m" as a number), and each one can cost a page rebuild in a fix round; the owner sees them
at gate 3. Report: `illustration_logic_free.txt` (round 2: `illustration_logic_free_round2.txt`).

## Conversation (`evals/conversation_eval.py`)

30 Hebrew replies at gates 1-3 (`evals/fixtures/conversation_intents.json`, some vague) through the real
gate classifier in the free profile ($0), and three scripted conversations with a fake model
(`tests/test_conversation_scenarios.py`). Files: `conversation_eval.csv`, `conversation_eval_summary.md`.

Gate classifier (nvidia/nemotron-3.5-lightning:free, google/gemma-4-26b-a4b-it:free, nvidia/nemotron-3.5-super-vl:free): 28/30 correct (93%).

| intent | correct |
| --- | --- |
| approve | 6/6 |
| back | 4/4 |
| cancel | 3/4 |
| change | 6/7 |
| question | 5/5 |
| status | 4/4 |

Misread:

- (structure) "הממ, לא בטוחה לגבי המבנה": expected change, got question
- (review) "לא משנה, נוותר": expected cancel, got approve

| scripted conversation (fake model) | result |
| --- | --- |
| test_scenario_1_five_screens_a_question_and_back_to_the_topics | passed |
| test_scenario_2_cancel_then_resume_in_a_new_program | passed |
| test_scenario_3_a_change_after_saving | passed |

The risky misread is "never mind, let's drop it" read as approval at gate 3. The file-writing [Y/N] that follows gate 3 still stops it: nothing is saved without an explicit Y.

## Final check on unseen material (28.11.2026)

Two lessons built in the exe, by the content owner, from material the agent had never seen (a fictional
dental-clinic network): a training deck on serving tense or angry patients (`customer_service.pptx`) and a
mandatory privacy procedure (`privacy_policy.docx`), both in `evals/fixtures/`. Balanced profile (Sonnet
writing, Gemini Flash checking), `MAX_COST_USD=1.5`. The lessons with their rebuilt reports:
[examples/holdout_training](../../examples/holdout_training) and
[examples/holdout_compliance](../../examples/holdout_compliance).

| | service (training) | privacy (compliance) |
| --- | --- | --- |
| screens | 6 | 12 |
| model calls | 39 | 40 |
| cost | $1.43 | $1.46 |
| time from the start of the build (with the gates) | 51 minutes | 26 minutes |
| web research | 8 searches, 3 facts verified, one used (gov.il) | none (compliance) |
| fix rounds | 1, then stopped at the cost cap before round 2 | 1, then stopped at the cap before its re-check |
| findings | 18: 14 fixed, 2 open, 2 maybe fixed (not re-checked) | 20: 10 fixed, 0 open, 10 maybe fixed |
| coverage of the source's key points (rebuilt report) | 53/55 (96%) | 27/33 (82%) |

**Manual check against the source: no factual error.** Every number and rule of both lessons was compared
with the slides and the procedure's sections (the numbers in the lessons were also checked in code: the only
ones not in the source are times and amounts inside question scenarios, and one verified web fact). What the
lessons leave out, the rebuilt reports now show: the "what to do when the target is not met" column for written
inquiries and complaints (service), and the permissions of the hygienist, the dentist and the IT supplier
(privacy). Three statements go a little beyond the wording, none contradicts it: privacy screen 12 option D says
the confidentiality statement is also signed in the first month (section 8.1 dates only the training); the
web fact says "community clinics" where the verified quote says "clinics"; and "the panic button summons a
professional" is drawn from "connected to the network's security center".

**Found by the check, and fixed** (`docs/dev_log/final_day_log.md`):

- the report listed as open findings whose quoted text the fix had already removed (no re-check after the
  cost cap): now a separate list, "maybe fixed, not checked again" (found in code);
- coverage called taught points missing (paraphrase, "two hours" vs "2 hours", Hebrew word forms, details of
  the training itself): dual forms and light stems, a small-model quote verified in code, and points about the
  training itself dropped; tested with both lessons (`tests/test_holdout_report.py`);
- "screen -" for a whole-lesson finding; list intros that are not sentences ("every employee"); lists from
  tables that drop columns or rows (writer principle, code check);
- the demo: a message typed while a gate waited started a new run and overwrote the conversation (the gate
  and `/resume` lost it, and "why" got "not found"); free models answering 429 for an hour without a word;
  files of two kinds mixed silently; `.env` looked for only next to the exe; a checker model that had left
  OpenRouter; "never mind, let's drop it" read as N with a comment by the code before any model.

The number of key points depends on how finely the small model splits the source (19 to 55 for the same deck in
different extractions), so coverage percentages are comparable within one report, not between runs.

## Real document from the web

(בדיקה על מסמך אמיתי מהאינטרנט.) A compliance lesson built by the content owner in the installed desktop app
on 29.11.2026, from a real public document downloaded from gov.il (`collection of id.pdf`: guidance on
collecting ID numbers and ID copies). The lesson with a report rebuilt after the 1.12 fixes:
[examples/internet_compliance](../../examples/internet_compliance) (`evals/rebuild_example.py`, no model calls).

| | |
| --- | --- |
| profile | free, $0 |
| screens | 8 |
| model calls | 19 (plus the checks that hit 429, which are not counted as calls) |
| time | 225 minutes, from loading the file to saving, including the waits for busy free models and the gates |
| coverage | 20 of 28 key points (71%) |
| findings | 33: 29 fixed (8 of them list intros fixed in code after the run, see below), 4 open |
| manual check | the owner read the lesson against the PDF: no factual errors |

What this run found, and what was fixed (`docs/dev_log/fixes_dec1_log.md`):

- **All 9 model checks failed with 429** at the end of the run (Hebrew, grounding, illustrations, pedagogy,
  diagram, three question checks, illustration logic), and gate 3 did not say so before approval. Now the
  check falls back to a checker of the writer's family (marked "less independent"), and when no model
  answers, gate 3 opens with a warning that names the checks that did not run. The report lists them as
  not run, never as passed. Rerunning the checks on the free models for the example was tried twice on
  2.12 at night; both hit 429 again, so the example keeps them as not run.
- **8 list intros stayed open** (a paragraph before a list without its colon, which the free writers did not
  fix in two rounds). A paragraph of 4 words or more now gets its colon in code; a shorter fragment stays a
  finding. In the example all 8 are fixed in code.
- **English reached the report**: an illustration removed with `not_possible: The screen text lists...`. The
  writer now gives its reason in Hebrew, and every English note on its way to the report or the UI is shown
  in Hebrew (`agent/display_he.py`).
- **Long run**: 225 minutes for 19 calls, almost all of it waiting for busy free models in the evening. The
  README now says so under the free-model limits.

## Desktop app (track B): the UI against the fake model

The desktop app is built (see [desktop/README.md](../../desktop/README.md)). Its check runs no model:
`desktop/scripts/screenshots.py` drives the built UI in Edge against `agent.cli --serve --fake-llm` (the pytest fake
model) through a whole lesson: a file added, the type gate, the clarifying question, a question and a change at
gate 1, a motif choice and a cancelled "back" at gate 2, the browser-check dialog, gate 3 with the preview,
saving, opening the lesson in the app, the summary download, help, a wrong key in Settings, the profile switch,
resume and a narrow window. The 19 screenshots and the downloaded summary are in [desktop/](desktop/).
For v1.0.0-rc3, `screenshots.py --acceptance` checks six things the owner asked for (chat bubbles for every
answer, a dropped file to gate 1, the change notes, resume with the history, the summary, the saved lesson):
6/6 passed, see [desktop/rc3/README.md](desktop/rc3/README.md).
`tests/test_api.py` covers the same flow through the API (16 tests, part of the pytest suite).

## Day 10: real run with the new checks

A free run that was stopped mid-way and resumed from its checkpoint, compared with day 9:
[day10/README.md](day10/README.md).

## Other files

- `day6_real_run_report.md`: report.md of a real free-profile run (day 6)
- `writer_bench.csv`: the day-5 benchmark that set the free writer order
- `key_points_short_winter.json`: the fixed key points used for coverage in eval 1
- `prices.json`: the OpenRouter prices used for theoretical costs
