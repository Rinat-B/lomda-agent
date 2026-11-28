# יומן פיתוח: אפליקציית Desktop (מסלול B)

ענף `desktop`, worktree ב-`C:\dev\lomda-desktop`. אין עבודה על main ואין push ל-main.

## שלב 1: תוכנית (28.11.2026)

- נכתב `docs/desktop_plan.md`: ארכיטקטורה, endpoints, שער כ-interrupt שהופך לכרטיס, SSE, הפעלת ה-sidecar מ-Tauri.
- ההחלטה המרכזית: ה-sidecar משתמש באותו מסלול קוד של ה-CLI (`run_question`, `run_graph`). מחליפים רק שלוש נקודות בזמן ריצה, בלי לשנות את הקבצים: `agent.console.show` (פלט לאירועים), `agent.cli.ask_gate` (שער שממתין לתשובה מה-UI), `agent.cli.open_preview` (תצוגה מקדימה ב-iframe).
- חסם: אין Node.js במחשב, והורדה של Node נחסמה. לכן ה-UI נבנה ב-GitHub Actions (job נפרד שמעלה את `ui-dist`), ואני מוריד את התוצר כדי לבדוק בדפדפן מול `--serve --fake-llm`.

## שינויים בקבצי ליבה (לקראת המיזוג)

| קובץ | שינוי | שלב |
| --- | --- | --- |
