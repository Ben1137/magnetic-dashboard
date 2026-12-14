# Magnetic Dashboard – מערכת דקלינציה מגנטית (מפ"י)

מערכת לניהול ולניתוח מדידות הדקלינציה בסוכה בבר גיורא (BGY): מסד PostgreSQL/PostGIS, מנוע מודלים מקומי
(WMM-2025, WMMHR-2025, IGRF-14), ממשק web פנימי שרץ על השרת geophyse1 (Windows Server).

## מבנה (בבנייה, שלב אחרי שלב)
```
backend/      Python: מנוע מודלים (geomag/), קריאת MEAS וקבצי .in, ניתוח, קריגינג, GEM, PostgreSQL (core/, db/)
frontend/     React + TypeScript (Vite, Mantine, Plotly), עברית/אנגלית (RTL/LTR). dist/ נבנה כאן ונשמר בריפו, כך שבשרת אין צורך ב-Node
server/       קבצי bat להתקנה, הפעלה, גיבוי וסנכרון; create_database.sql; config.example.ini
docs/         SETUP_geophyse1.md – התקנה על השרת
legacy/       גרסת Streamlit הראשונה – לעיון בלבד, לא מתוחזקת (תוסר כשהממשק החדש יכסה הכל)
```

## תוכנית
| שלב | תוכן |
|---|---|
| 0 | בסיס: ליבת Python, סכמת מסד, סקריפטים לשרת |
| 1 | FastAPI מול PostgreSQL + שלד React, ניווט, מסך סקירה |
| 2 | מחשבוני NOAA (5 + קואורדינטות), ייצוא Excel/PNG, מתג עברית/English |
| 3 | קבצי .in: בדיקה, תיקון תאריך ושמירה; סנכרון תיקייה; הזנת תצפיות והחלטות כלול/פסול |
| 4 | מוצר שנתי וקצב, פרסום ערך שנתי, ייצוא MEAS מהמסד, דוח שנתי בעברית/אנגלית |
| 5 | השוואות: שנה מול שנה, התאמת מגמה ותחזית, מודל מול מדידה, תקופה מול תקופה (t-test), היסטוריה 1984-, תחנות נוספות; ייבוא טבלאות ו-MEAS |
| 6 | מפה (MapLibre) עם נקודות שדה והשוואת שתי נקודות, טעינת שכבת QGIS, קריגינג (שארית ממודל), דלתא מודל-קריגינג, אימות צולב, ייצוא Excel/PNG/GeoTIFF ושמירת רשתות ב-PostGIS |
| 7 | GEM |
| 8 | כניסה ארגונית (AD) |

נתוני המדידה (Meas.xlsx, קבצי .in) **לא** נשמרים בריפו – מעתיקים אותם לשרת בנפרד.

## פיתוח
```bash
# שרת (מתוך תיקיית הריפו; צריך config.ini עם חיבור ל-PostgreSQL)
pip install -r backend/requirements.txt
cd backend && python -m api            # http://127.0.0.1:8501 , תיעוד API: /api/docs

# ממשק (מחשב פיתוח בלבד)
cd frontend && npm install
npm run dev                            # http://127.0.0.1:5173 , מפנה את /api לשרת
npm run build                          # בונה frontend/dist – לעשות commit לפני push
```

## בדיקות
```bash
cd backend && pytest -q    # בדיקות ה-API מדלגות אם אין מסד טעון
```

## אבטחה
השרת מאזין רק ל-127.0.0.1, ועונה רק לבקשות שמופנות ל-localhost. הגדרה אחרת ב-`config.ini` נדחית עד שתהיה כניסה ארגונית (שלב 8).
`config.ini` (סיסמת המסד) לא נכנס לריפו.
