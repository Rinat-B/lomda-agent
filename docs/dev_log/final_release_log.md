# יומן סגירה ושחרור v1.0.0 (4.12.2026)

כללים: free בלבד, תקרה $0.15. כל תיקון ב-commit נפרד, ו-pytest מלא עובר. עד 05:30 תיקונים, ומשם תיעוד ושחרור. ההחלטות נרשמות כאן, בלי לחכות לאישור.

## חלק א': תיקונים
- **סעיפים 1, 2 ו-3** (טקסט חופשי בבחירה ממוספרת, מועמדי מוטיב זהים, כפתור "עוד" / "פחות"): בוצעו לפני הסבב, ומסומנים "קיים".
  - commit 535d72b: 1 ו-2, עם 13 בדיקות ב-[tests/test_free_text_choices.py](../../tests/test_free_text_choices.py).
  - commit 7c092af: 3, עם [Clamp.jsx](../../desktop/ui/src/Clamp.jsx) והצילום `evals/results/desktop/rc5/00_more_opens_a_cut_card.png`.
  - הפירוט ב-[fixes_dec3_log.md](fixes_dec3_log.md).
  - לסעיפים 1 ו-2 אין תרחיש צילום. הם נבדקו ב-pytest, ברמת ה-API (`ApiGates.resolve`) וברמת הצומת. ההחלטה: לא לבזבז זמן על תרחיש Playwright, כי הזמן הולך לסעיפים 4–8.
- **סעיף 4 (ממצא 16), מקורות רשת לפי שם האתר:**
  - **הסיבה:** חבילת המקורות נכתבת לקובץ `web_sources.md` ונקראת דרך ה-MCP כמו כל קובץ, ולכן כל עובדה קיבלה את המקור "web_sources.md, פסקה N".
  - **התיקון:**
    - `source_package.web_locators` מחלק את הקובץ לפי כותרות `## N.`. כל פסקאות העובדה מקבלות locator של רשת: האתר, הקישור וכותרת הדף.
    - `CommandHandler._add_path` מפעיל את זה כשהקובץ הוא קובץ חבילה.
    - כך השער (`rag.source.web`), שורת המקור ללומד (`writer.source_line`) והדוח (`report.web_lines`, עם הקישור) מציגים את האתר.
  - **בדיקות:** [tests/test_package_web_sources.py](../../tests/test_package_web_sources.py), 3 בדיקות. pytest מלא: 720 עברו.
