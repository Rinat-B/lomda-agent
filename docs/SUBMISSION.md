# הגשה: Lomda Builder Agent

- **ריפו:** https://github.com/Rinat-B/lomda-agent
- **Release v1.0.0:** https://github.com/Rinat-B/lomda-agent/releases/tag/v1.0.0

**הסוכן במשפט אחד:** סוכן LangGraph שהופך מצגת, מסמך או עובדות מאומתות מהרשת ללומדה אינטראקטיבית בעברית, עם אישור של בעל התוכן בכל שלב מרכזי.

## איך מריצים
- **CLI:**
  1. מורידים את `agent.zip` מה-Release ומחלצים, או מורידים את `agent.exe` לבד.
  2. מעתיקים את `.env.example` ל-`.env` ליד ה-exe.
  3. מריצים את `agent.exe` בטרמינל.
  - אם SmartScreen עוצר: "More info" ואז "Run anyway".
- **Desktop:** מריצים את `LomdaBuilder-Setup.exe` מה-Release, ובפתיחה הראשונה מדביקים את המפתח במסך "הגדרות".

## מה צריך ב-.env
- **`OPENROUTER_API_KEY`:** מפתח OpenRouter אישי. בפרופיל `free` (ברירת המחדל) המודלים לא עולים כסף. רק חיפוש ברשת עולה, כ-$0.08 ללומדת הכשרה.
- **`MAX_COST_USD`:** אופציונלי. תקרת ההוצאה לריצה, ברירת מחדל 1.5$.
- **`LANGSMITH_API_KEY`:** אופציונלי, לניטור.

## איפה נמצא מה
- **צ'קליסט הדרישות (נספח 7):** [docs/REQUIREMENTS_CHECKLIST.md](REQUIREMENTS_CHECKLIST.md)
- **Evals:**
  - [evals/results/](../evals/results/): compare_models.csv, cost_eval.csv ו-scope_eval.csv.
  - הסבר ב-[evals/results/README.md](../evals/results/README.md).
- **דוגמאות:** [examples/](../examples/)
  - holdout_training: הכשרה.
  - holdout_compliance: ציות.
  - internet_compliance: מסמך אמיתי מהאינטרנט.
- **מגבלות ידועות:** ב-[README.md](../README.md), בסעיפים "מגבלות ידועות" ו"מגבלות ידועות של ה-Desktop".
