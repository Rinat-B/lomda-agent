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

## שלב 3: ממשק React (29.11.2026)

- `desktop/ui`: React 18 ו-Vite, JSX בלי TypeScript (בלי Node מקומי, שגיאת טיפוס הייתה מתגלה רק ב-CI). RTL, עברית, מצב כהה לפי מערכת ההפעלה.
- כל הטקסטים מ-`messages_he.json`: ה-UI מייבא את הקובץ בזמן build (`desktop.ui.*`, ושאר המפתחות כשצריך).
- צ'אט עם פס סטטוס (`INFO`, `COST`, `HITL`) נפרד מההודעות, ושורת מצב למעלה (מוכן / עובד: <שלב> / ממתין לתשובה שלך).
- כרטיסי שער: לאשר, לשנות (שדה טקסט), לחזור (בחירת יעד, ואז חלון אישור עם מה שירוץ שוב), לשאול, ו"לעצור כאן". בשער 2: בחירת מוטיב ועובדות שלא אומתו. בשער 3: iframe של הלומדה.
- חלונות HITL עם כן ולא: בדיקת דפדפן (הרצת קוד), כתיבת קבצים, תקרת עלות, ואישור חזרה או ביטול.
- פס צד: קבצים, MCP (עם שדה התחברות כשהשרת דורש), עלות ושימוש (לפי שלב ולפי מודל), פרופיל מודלים (החלפה אחרי חלון עם ההסבר על העלות).
- עזרה, תקציר שיחה (הורדת קובץ), המשך שיחה, שיחה חדשה, הגדרות (מפתח OpenRouter, נשמר מחוץ לריפו).
- גרירת קבצים לכל החלון עם שכבת "שחררו כאן". ב-Tauri כיביתי את `dragDropEnabled` כדי שאירועי ה-drop יגיעו ל-React.
- הודעות המשתמש נשלחות כאירוע `user` מה-sidecar, ושיחה חדשה כאירוע `session_new`, כך שרענון הדף בונה את השיחה מחדש מהאירועים.
- בדיקה בדפדפן: ה-UI נבנה ב-CI (job ‏`ui`, הצליח בניסיון הראשון), הורד ל-`desktop/ui/dist`, וה-sidecar מגיש אותו ב-`/`. `desktop/scripts/screenshots.py` מריץ ב-Edge לומדה שלמה מול `--serve --fake-llm`: העלאה, שער סוג, הבהרה, שאלה בשער, שינוי, מוטיב, חזרה (בוטלה בחלון), בדיקת דפדפן (לא), סקירה עם iframe, שמירה (כן), פתיחת הלומדה, תקציר, עזרה, שגיאת מפתח, החלפת פרופיל, המשך שיחה, חלון צר. 19 צילומים ב-`evals/results/desktop/`.
- תיקונים אחרי הצילומים: שורות `[INFO]` שאינן כניסה לצומת עוברות לפס הסטטוס; תבליט כפול ברשימת הקבצים; iframe נמוך יותר למוטיב.

## שלב 4: Tauri ו-Release

- `desktop/src-tauri`: Tauri 2 עם `tauri-plugin-shell`. `main.rs` בוחר פורט פנוי, מפעיל את `binaries/agent` עם `--serve --port N`, מעביר `OPENROUTER_API_KEY` מ-`settings.json`, `LOMDA_SETTINGS_FILE` ו-`LOMDA_PARENT_PID`, קורא את הפלט של ה-sidecar (כדי שה-pipe לא יתמלא), וסוגר אותו ב-`RunEvent::Exit`. הדף מקבל את הפורט מהפקודה `api_port` ומחכה ל-`/api/health`.
- ה-sidecar יוצא בעצמו כשתהליך האב נעלם (בדיקת PID כל 2 שניות), למקרה שהחלון קרס.
- NSIS בהתקנה למשתמש (`currentUser`), כדי ש-`data/` ו-`output/` ליד ה-exe יהיו ניתנים לכתיבה.
- אייקון: `app-icon.png` צויר ב-Edge (Playwright), והאייקונים נוצרים ב-CI עם `tauri icon`.
- `.github/workflows/desktop.yml`: job ‏`ui` בכל push לענף desktop, ו-job ‏`installer` כשבהודעת ה-commit יש `[build]` או בהרצה ידנית. הסיבה: `workflow_dispatch` עובד רק כשהקובץ נמצא בענף ברירת המחדל (main), ואסור לי לגעת ב-main.
- ריצה 46195656116 (commit עם `[build]`): הצליחה בניסיון הראשון, 10:40 דקות. כל הבדיקות עברו, `agent.exe` נבנה, בדיקת העשן של `--serve` (health ו-MCP מחובר) עברה, ו-tauri-action בנה את `Lomda Builder_0.1.0_x64-setup.exe` (101 MB).
- artifact: `lomda-desktop-installer` ב-https://github.com/Rinat-B/lomda-agent/actions/runs/46195656116 (נשמר עד 28.12.2026).
- לא נבדק: התקנה והרצה של המתקין על מחשב אמיתי (לא התקנתי תוכנה על המחשב בלי אישור).
- נבדק בקוד: ה-sidecar רץ בלי חלון קונסולה, ותהליכי הבן שלו לא פותחים חלון: `mcp` מפעיל את שרת ה-MCP עם `CREATE_NO_WINDOW`, ו-Playwright מפעיל את ה-driver עם `SW_HIDE`.

## שינויים בקבצי ליבה (לקראת המיזוג)

| קובץ | שינוי | שלב |
| --- | --- | --- |
| `agent/cli.py` | הדגלים `--serve`, `--port`, `--fake-llm`; `--serve` קורא ל-`agent.api.server.serve` (9 שורות) | 2 |
| `agent/assets/messages_he.json` | מקטע `desktop` כמפתח הראשון בקובץ (טקסטים של ה-UI, שערים ושגיאות API). שום מפתח קיים לא השתנה | 2 |
| `requirements.txt` | fastapi, uvicorn, python-multipart | 2 |
| `scripts/build.ps1` | `--hidden-import agent.api.server` ו-`--collect-submodules uvicorn` | 2 |
