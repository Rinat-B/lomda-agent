# Finding 12(e): the web request at gate 1, replayed with the real models

Conversation `155fc1c9` (data privacy ngo.pdf), a copy of the desktop app's database, 02.12.2026 19:43. Request sent through the change box: "אני רוצה גם מידע עדכני מהאינטרנט על אבטחת מידע בעמותות".

- Lesson type in the conversation: training
- [Y/N] proposal shown: yes (לחפש ברשת: "אני רוצה גם מידע עדכני מהאינטרנט על אבטחת מידע בעמותות". עד 2 חיפושים, כ-$0.014 (חיפוש עולה כסף גם במודל חינמי). רק עובדות שאאמת מול הדף ייכנסו, ואחר כך אעדכן את המפה.)
- Answer: Y
- Searches in this conversation so far: 4
- Web facts: 9 (1 verified, 5 unverified, 3 rejected)
- Web sources on the map: 0
- Change note at the gate: חיפשתי ברשת "אני רוצה גם מידע עדכני מהאינטרנט על אבטחת מידע בעמותות" ולא מצאתי מקורות מאומתים (מקור רשמי שהציטוט נמצא בדף), ולכן המפה לא השתנתה בגלל החיפוש.
- Model calls: 6, cost $0.0140, 100 s

## Web facts

- W1 rejected (law.co.il): הרשות להגנת הפרטיות מרכזת בעמוד אחד את ההנחיות, מסמכי המדיניות, המדריכים והפרסומים שלה, ובהם מדריך ההתקשרות עם ספקי מיקור חוץ ומדריך צמצום מידע. | law.co.il: not an official, academic or recognised safety/health source
- W2 rejected (law.co.il): לאחר שתיקון 13 לחוק הגנת הפרטיות נכנס לתוקף ב־14.8.2025 עדכנה הרשות להגנת הפרטיות רבים ממסמכיה, וניתן לזהות את המסמכים המעודכנים לפי סימון ייעודי. | law.co.il: not an official, academic or recognised safety/health source
- W3 unverified (gov.il): הרשות להגנת הפרטיות מפרסמת מדריך מקצועי ליישום הוראות תיקון 13 לחוק הגנת הפרטיות, שנכנס לתוקף ב־14 באוגוסט 2025, המיועד ליועצים משפטיים, לאנשי אבטחת מידע ולארגונים ציבוריים ופרטיים. | page not loaded: HTTP 403
- W4 unverified (gov.il): הרשות להגנת הפרטיות פרסמה דוח ממצאי פיקוח רוחב שבו נבדקו 33 עמותות וארגוני מגזר שלישי בתחומי אבטחת מידע, בקרה ארגונית, ניהול מאגרי מידע והעברת מידע בין גופים ציבוריים. | the quote is not on the page
- W5 unverified (gov.il): בשנת 2024 נמשכה העלייה בכמות אירועי אבטחת המידע שנרשמה מתחילת מלחמת חרבות ברזל, הן אירועים שדווחו לרשות והן אירועים שטופלו על ידה באופן יזום. | the quote is not on the page
- W6 verified (library.mevaker.gov.il): דפוסי התקיפה השתנו לאורך המלחמה: בתחילתה התמקדו אירועי הסייבר באירועי השפעה ומניעת גישה, בהמשך במתקפות לגרימת נזק כגון מחיקת מידע, ובשנת 2024 במיקוד באיסוף מידע לצרכי מודיעין.
- W7 rejected (sba.org.il): מערך הסייבר הלאומי מספק לחברות ולעסקים קטנים בישראל שירותים וכלים מקצועיים המאפשרים להתמודד עם איומי סייבר ולהגביר את רמת המוכנות וההגנה. | sba.org.il: not an official, academic or recognised safety/health source
- W8 unverified (gov.il): תורת ההגנה של מערך הסייבר נועדה למזער את סיכוני הסייבר של ארגונים במשק הישראלי. | page not loaded: HTTP 403
- W9 unverified (gov.il): תורת ההגנה מגדירה מתודה סדורה המובילה את הארגון לבניית תוכנית עבודה רב שנתית להגנה על הארגון. | page not loaded: HTTP 403

## Progress lines the owner saw

- השיחה עד כאן:
- שער 1
- מחקר ברשת
- המודל nvidia/nemotron-3.5-lightning:free לא זמין (OpenAITimeoutError) ויידלג עד סוף השיחה. עוברים למודל הבא: google/gemma-4-26b-a4b-it:free
- המודל google/gemma-4-26b-a4b-it:free נכשל (429). עוברים למודל הבא: nvidia/nemotron-3.5-super-vl:free
- מחפש: רשות הסייבר הלאומית הנחיות אבטחת מידע ארגונים קטנים עמותות
- מחפש: רשות הסייבר הלאומית הנחיות אבטחת מידע ארגונים קטנים עמותות
- המודל google/gemma-4-26b-a4b-it:free נכשל (429). עוברים למודל הבא: nvidia/nemotron-3.5-super-vl:free
- בודק מקור 1/3: sba.org.il
- נפסל (sba.org.il): sba.org.il: לא מקור רשמי, אקדמי או מוכר
- בודק מקור 2/3: gov.il
- לא אומת (gov.il): הדף לא נטען
- בודק מקור 3/3: gov.il
- לא אומת (gov.il): הדף לא נטען
- מחקר ברשת: 2 חיפושים, 0 עובדות מאומתות, 2 לא מאומתות, 1 נפסלו (מקור לא מתאים).
- מפת נושאים
- שער 1

## Topics after the request

- תפקיד העמותות ומיזעור מידע: {"file": "data privacy ngo.pdf", "page": 1}
- אבטחת אתר האינטרנט: {"file": "data privacy ngo.pdf", "page": 1}
- הגנה על מחשבים ורשת: {"file": "data privacy ngo.pdf", "page": 1}, {"file": "data privacy ngo.pdf", "page": 2}
- ניהול סיסמאות והרשאות גישה: {"file": "data privacy ngo.pdf", "page": 1}
- הדרכת עובדים ומתנדבים: {"file": "data privacy ngo.pdf", "page": 1}
- גלישה מאובטחת והצפנת מידע: {"file": "data privacy ngo.pdf", "page": 2}
- גיבויים, מחיקה ומיקור חוץ: {"file": "data privacy ngo.pdf", "page": 2}
- פרסומים ועדכונים מקוונים ברשות: {"file": "data privacy ngo.pdf", "page": 2}
