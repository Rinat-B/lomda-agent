# צ'קליסט דרישות הפרויקט (נספח 7)

נבדק ב-4.12.2026 מול הקוד, הבדיקות האוטומטיות (pytest מלא: 731 עברו) והתוצאות השמורות.

הסימון ✔ ניתן רק לסעיף שיש לו מימוש בקוד וגם בדיקה, הרצה או קובץ תוצאות. בכל סעיף מצוין איפה למצוא אותו.

## הסוכן

| סעיף | ✔/✘ | איפה |
| --- | --- | --- |
| משימה ספציפית, לא צ'אט כללי | ✔ | הסוכן בונה לומדות בלבד. בקשה מחוץ לתחום נדחית בצומת `scope_check` ([agent/nodes.py](../agent/nodes.py)). התוצאות ב-[evals/results/scope_eval.csv](../evals/results/scope_eval.csv). |
| LangGraph עם צמתים וקשתות | ✔ | `StateGraph` עם 11 קשתות מותנות ([agent/graph.py](../agent/graph.py)). התרשים מופיע ב-README. |
| OpenRouter, חינמי ובתשלום | ✔ | פרופיל `free` ופרופיל `balanced` ב-[agent/models.yaml](../agent/models.yaml). הקריאות עוברות דרך [agent/llm.py](../agent/llm.py), והמעבר בין הפרופילים בפקודה `/model`. |
| GuardRails | ✔ | בדיקת תחום (`scope_check`). זיהוי הזרקת הוראות במקור: `guards.scan_chunks` ([agent/guards.py](../agent/guards.py)) ו-[agent/assets/injection_patterns.json](../agent/assets/injection_patterns.json). ניקוי SVG ב-[agent/svg_clean.py](../agent/svg_clean.py), ותווים זרים ב-[agent/foreign_chars.py](../agent/foreign_chars.py). |
| Gates | ✔ | שלושה שערי סקירה (מפת נושאים, מבנה, לומדה) עם `interrupt`: `_review_gate` ב-[agent/nodes.py](../agent/nodes.py) ו-[agent/gates.py](../agent/gates.py). |
| Evaluator | ✔ | הצומת `evaluator` ([agent/nodes.py](../agent/nodes.py)). הבודקים ב-[agent/checkers.py](../agent/checkers.py): בדיקות בקוד ובדיקות של מודל. סבבי התיקון ב-[agent/evaluation.py](../agent/evaluation.py). |
| HITL עם [Y/N] לפני פעולות רגישות | ✔ | אישור [Y/N] לפני כל אחת מהפעולות האלה: הרצת קוד (`browser_check`), כתיבת קבצים (`write_files`), חריגה מתקרת העלות ([agent/cost_cap.py](../agent/cost_cap.py)), חיפוש בתשלום, חזרה אחורה וביטול. בדיקות ב-tests/test_cost_cap.py ו-tests/test_commands.py. צילום: [09_hitl_browser_check.png](../evals/results/desktop/09_hitl_browser_check.png). |

## הרחבות

| סעיף | ✔/✘ | איפה |
| --- | --- | --- |
| RAG | ✔ | `ChunkIndex` ([agent/tools.py](../agent/tools.py)). |
| Web-Search | ✔ | חיפוש ב-OpenRouter, ואימות כל ציטוט מול הדף שלו ([agent/research.py](../agent/research.py)). |
| Code-Exec | ✔ | `browser_check`: ההמחשות רצות ב-Chromium דרך Playwright ([agent/illustrations.py](../agent/illustrations.py)). |
| MCP | ✔ | שרת stdio משלנו: [agent/mcp_servers/source_reader.py](../agent/mcp_servers/source_reader.py). הלקוח ב-[agent/mcp_client.py](../agent/mcp_client.py). |
| LangSmith | ✔ | [agent/tracing.py](../agent/tracing.py). פועל רק כשיש `LANGSMITH_API_KEY`, וכל ריצת eval מתויגת בשם הניסוי. |

## CLI

| סעיף | ✔/✘ | איפה |
| --- | --- | --- |
| CLI אינטראקטיבי | ✔ | [agent/cli.py](../agent/cli.py) ו-[agent/commands.py](../agent/commands.py). |
| Streaming: `[INFO] Entering Node: ...` בכל צומת | ✔ | `run_graph` ב-[agent/cli.py](../agent/cli.py). נבדק ב-tests/test_lesson_flow.py. |
| עלויות ושימוש בסיום | ✔ | שורת `[COST]` אוטומטית בסיום, והפקודה `/cost`. נבדק ב-tests/test_cost_cap.py. |
| שגיאות ברורות | ✔ | `report_error` מדפיס שורת `[ERROR]` אחת בעברית ([agent/errors.py](../agent/errors.py)). נבדק ב-tests/test_errors.py. |
| `help` ו-`?` עובדים | ✔ | `HELP_WORDS` ב-[agent/commands.py](../agent/commands.py). נבדק ב-`test_help_shows_guide` עם help, ?, HELP ו-/help. |
| קבצים לפי נתיב | ✔ | `/add <path>`, וגם נתיב שמופיע בתוך הודעה ([agent/commands.py](../agent/commands.py)). |
| `/mcp`: השרתים הפעילים, ואוטנטיקציה דרך ה-prompt | ✔ | `mcp_list` מציג את השרתים. `/mcp auth <name>` שואל את הסוד בלי להציג אותו (getpass), שומר אותו לשיחה בלבד ומעביר אותו לשרת כמשתנה סביבה (`MCPManager.set_credentials`). נבדק ב-tests/test_commands.py, ארבע בדיקות `test_mcp_auth_*`. |
| [בונוס] ייצוא תקציר לקובץ טקסט | ✔ | `/summary [path]` ב-CLI, וכפתור "צור תקציר שיחה" ב-Desktop ([agent/summary.py](../agent/summary.py)). נבדק ב-tests/test_summary.py. |

## Evals

כל eval נשמר ב-CSV נפרד ב-[evals/results/](../evals/results/).

| סעיף | ✔/✘ | איפה |
| --- | --- | --- |
| compare_models: LLM-as-judge לפי rubric, שופט קבוע, זמן | ✔ | [evals/compare_models.py](../evals/compare_models.py) ו-[rubric.md](../evals/rubric.md). השופט הקבוע הוא `google/gemini-3.8-flash`. התוצאות ב-[compare_models.csv](../evals/results/compare_models.csv): 9 ריצות, עם עמודת `duration_sec`. |
| cost_eval: מודל בתשלום, עלות לפי שלב וכוללת, עלות תיאורטית לחינמיים | ✔ | [evals/cost_eval.py](../evals/cost_eval.py). התוצאות ב-[cost_eval.csv](../evals/results/cost_eval.csv): Sonnet 5.5 ו-Gemini 3.8 Flash בתשלום, 9 צמתים, ו-52 שורות חינמיות עם עלות תיאורטית. |
| scope_eval: לפחות 5 שאלות מחוץ לתחום, refusal rate | ✔ | [evals/scope_eval.py](../evals/scope_eval.py). התוצאות ב-[scope_eval.csv](../evals/results/scope_eval.csv): 10 שאלות מחוץ לתחום בכל פרופיל, כולן סורבו (100%). |

ה-CSV מ-20.11.2026 והם עדכניים. בסבב הזה לא הרצתי אותם מחדש, כדי לא לשלם.

## הפצה ומבנה

| סעיף | ✔/✘ | איפה |
| --- | --- | --- |
| agent.exe עצמאי (PyInstaller) | ✔ | [scripts/build.ps1](../scripts/build.ps1) עם `--onefile --console`. ה-exe נבנה מקומית, ו-`agent.exe --version` רץ. |
| Release עם ה-exe | ✔ | [.github/workflows/release.yml](../.github/workflows/release.yml) מעלה שלושה קבצים: agent.exe, agent.zip ו-LomdaBuilder-Setup.exe. |
| requirements.txt | ✔ | [requirements.txt](../requirements.txt) |
| .env.example עם שמות המפתחות, בלי ערכים | ✔ | [.env.example](../.env.example): OPENROUTER_API_KEY, LANGSMITH_*, PROFILE, MAX_COST_USD. |
| .env לא ב-git, גם לא בהיסטוריה | ✔ | `.gitignore` כולל `.env`. `git log --all -- .env` ריק. |
| מבנה תיקיות | ✔ | קיימים: agent/__init__.py, graph.py, nodes.py, tools.py, cli.py. evals/compare_models.py, cost_eval.py, scope_eval.py, rubric.md, results/. בשורש: manifest.json, requirements.txt, README.md, .env.example. |
| manifest.json תקין ומלא | ✔ | [manifest.json](../manifest.json), נבדק ב-tests/test_manifest.py. |
| README מפורט | ✔ | [README.md](../README.md) |
| [בונוס] מסלול B: Desktop עם React, Tauri ו-FastAPI sidecar | ✔ | ממשק React ב-[desktop/ui/](../desktop/ui/), מעטפת Tauri ב-[desktop/src-tauri/](../desktop/src-tauri/), ושרת FastAPI עם SSE ב-[agent/api/](../agent/api/) שרץ דרך `agent.exe --serve`. מתקין NSIS ב-Release. צילומים ב-[evals/results/desktop/](../evals/results/desktop/). |

## פערים שנמצאו בבדיקה ותוקנו

- **manifest.json:**
  - `creator_name` עודכן ל-Rinat-B.
  - `release_date` עודכן לתאריך התג.
  - `download_url` עודכן לכתובת הישירה של agent.exe ב-v1.0.0.
  - הדוגמאות בעברית.
- **הערה ב-`examples/internet_compliance/report.md`:** הוחלפה בנוסח המדויק שנדרש.
