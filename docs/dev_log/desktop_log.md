# יומן פיתוח: אפליקציית Desktop (מסלול B)

ענף `desktop`, worktree ב-`C:\dev\lomda-desktop`. אין עבודה על main ואין push ל-main.

## שלב 1: תוכנית (28.11.2026)

- נכתב `docs/desktop_plan.md`: ארכיטקטורה, endpoints, שער כ-interrupt שהופך לכרטיס, SSE, הפעלת ה-sidecar מ-Tauri.
- ההחלטה המרכזית: ה-sidecar משתמש באותו מסלול קוד של ה-CLI (`run_question`, `run_graph`). מחליפים רק שלוש נקודות בזמן ריצה, בלי לשנות את הקבצים: `agent.console.show` (פלט לאירועים), `agent.cli.ask_gate` (שער שממתין לתשובה מה-UI), `agent.cli.open_preview` (תצוגה מקדימה ב-iframe).
- חסם: אין Node.js במחשב, והורדה של Node נחסמה. לכן ה-UI נבנה ב-GitHub Actions (job נפרד שמעלה את `ui-dist`), ואני מוריד את התוצר כדי לבדוק בדפדפן מול `--serve --fake-llm`.

## שלב 2: FastAPI sidecar (29.11.2026)

- `agent/api/`: `server.py` (endpoints ו-uvicorn), `runtime.py` (שיחה אחת, worker thread אחד, אותו `run_turn`/`run_graph` של ה-CLI), `gates.py` (interrupt הופך לאירוע gate, והתשובה מה-UI הופכת לאותו ערך resume של ה-CLI), `events.py` (אירועים עם id ו-SSE עם Last-Event-ID), `fake_llm.py`, `settings.py`.
- `agent.exe --serve --port N [--fake-llm]`. במצב fake: המודל המזויף של `tests/test_lesson_flow.py`, בלי חיפוש ברשת ובלי בדיקת המודלים ב-OpenRouter. עובד מהקוד בלבד (ה-exe לא כולל את tests).
- "לחזור" לא עובר דרך המסווג: ה-UI מקבל את טקסט ההצעה (`GET /api/gate/back`), מאשר, ואז ה-worker זורק `GoBack` כמו ה-CLI.
- הודעה בצ'אט כששער ממתין היא הטקסט החופשי של השער (כמו הקלדה בשער ב-CLI). `/cost` ודומיו רצים במקום.
- `tests/test_api.py`: 13 בדיקות (לומדה שלמה דרך ה-API עד השמירה, שינוי בלי טקסט, שאלה בשער, חזרה, עצירה והמשך, busy, SSE). כל החבילה: 581 עברו.
- בדיקת עשן: `--serve --fake-llm`, העלאת `sample.pptx`, MCP אמיתי (תת-תהליך), ריצה עד שער הסוג, SSE תקין.

## שינויים בקבצי ליבה (לקראת המיזוג)

| קובץ | שינוי | שלב |
| --- | --- | --- |
| `agent/cli.py` | הדגלים `--serve`, `--port`, `--fake-llm`; `--serve` קורא ל-`agent.api.server.serve` (9 שורות) | 2 |
| `agent/assets/messages_he.json` | מקטע `desktop` כמפתח הראשון בקובץ (טקסטים של ה-UI, שערים ושגיאות API). שום מפתח קיים לא השתנה | 2 |
| `requirements.txt` | fastapi, uvicorn, python-multipart | 2 |
| `scripts/build.ps1` | `--hidden-import agent.api.server` ו-`--collect-submodules uvicorn` | 2 |
