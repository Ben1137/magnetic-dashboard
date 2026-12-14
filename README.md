# Magnetic Dashboard – מערכת דקלינציה מגנטית (מפ"י)

מערכת לניהול ולניתוח מדידות הדקלינציה בסוכה בבר גיורא (BGY): מסד PostgreSQL/PostGIS, מנוע מודלים מקומי
(WMM-2025, WMMHR-2025, IGRF-14), ממשק web פנימי שרץ על השרת geophyse1 (Windows Server).

## מבנה (בבנייה, שלב אחרי שלב)
```
backend/      Python: מנוע מודלים (geomag/), קריאת MEAS וקבצי .in, ניתוח, קריגינג, GEM, PostgreSQL (core/, db/)
frontend/     React + TypeScript (שלב 1 ואילך)
server/       קבצי bat להתקנה, הפעלה, גיבוי וסנכרון; create_database.sql; config.example.ini
docs/         SETUP_geophyse1.md – התקנה על השרת
legacy/       גרסת Streamlit הראשונה (לעיון, תוסר כשהממשק החדש יכסה הכל)
```

## תוכנית
| שלב | תוכן |
|---|---|
| 0 | בסיס: ליבת Python, סכמת מסד, סקריפטים לשרת (הקומיט הזה) |
| 1 | FastAPI מול PostgreSQL + שלד React, ניווט, מסך סקירה |
| 2 | מחשבוני NOAA |
| 3 | קבצי .in, סנכרון תיקייה, הזנת תצפיות |
| 4 | מוצר שנתי, ניפוי רעשים, דוח שנתי |
| 5 | השוואות ומגמות |
| 6 | מפה, שכבת QGIS, קריגינג ודלתא מודל-קריגינג |
| 7 | GEM |
| 8 | כניסה ארגונית (AD) |

נתוני המדידה (Meas.xlsx, קבצי .in) **לא** נשמרים בריפו – מעתיקים אותם לשרת בנפרד.

## בדיקות
```bash
cd backend && pip install -r requirements.txt && pytest -q
```
