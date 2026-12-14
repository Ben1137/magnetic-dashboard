# הקמת המערכת על השרת geophyse1 (Windows Server וירטואלי)

המבנה: **PostgreSQL + PostGIS** הוא המסד הראשי (מחליף את עדכון MEAS.xlsx הידני). **הדשבורד** (שרת Python/FastAPI עם ממשק React מוכן מראש, בלי Node בשרת)
רץ על אותו שרת. עמוס מפעיל אותו בעצמו מ-`run_dashboard.bat` (אין הפעלה אוטומטית), והוא נפתח בדפדפן של השרת בכתובת `http://localhost:8501`.

**אבטחה:** הדשבורד מאזין רק ל-127.0.0.1, ואין כלל חומת אש פתוח. לכן אי אפשר להגיע אליו מחוץ לשרת, גם לא מהרשת הארגונית, עד שפותחים אותו במכוון (ראו "גישה מהרשת הארגונית").
קבצי השטח (`.in`, Excel נוספים) נטענים דרך הדשבורד ישר למסד. Excel נשאר רק לייבוא ראשוני ולייצוא.

```
C:\GeoMag\
   magnetic_dashboard\      ← התיקייה הזו (קוד, bat, config.ini)
   Meas.xlsx                ← לייבוא הראשוני
```

## שלב 1 – התקנת PostgreSQL 16 + PostGIS
1. מורידים את ה-Installer של EDB ל-Windows x86-64, גרסה 16: https://www.postgresql.org/download/windows/
2. בהתקנה: לשמור את סיסמת המשתמש `postgres`, פורט 5432, Locale ברירת מחדל.
3. בסוף ההתקנה נפתח **Stack Builder** ← בוחרים את השרת ← *Spatial Extensions* ← **PostGIS 3.x Bundle for PostgreSQL 16** ← מתקינים.
   (אם אין לשרת אינטרנט: מורידים במחשב אחר את ה-Installer ואת PostGIS bundle מ-https://download.osgeo.org/postgis/windows/pg16/ ומעבירים.)

התקנה שקטה (אופציונלי, PowerShell כמנהל):
```powershell
.\postgresql-16.x-windows-x64.exe --mode unattended --superpassword "CHANGE_ME_PG" --serverport 5432
```

## שלב 2 – יצירת המסד והמשתמשים
עורכים את הסיסמאות בקובץ `server\create_database.sql`, ואז ב-CMD:
```bat
cd C:\GeoMag\magnetic_dashboard
"C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -f server\create_database.sql
```
נוצרים שלושה משתמשים: `geomag_admin` (בעלים), `geomag_app` (הדשבורד: קריאה וכתיבה), `geomag_read` (QGIS: קריאה בלבד).

## שלב 3 – Python
מתקינים Python 3.12 64-bit מ-python.org, ומסמנים "Add python.exe to PATH" ו-"py launcher".
ל-geophyse1 יש אינטרנט, ולכן `install_server.bat` מתקין ישירות מ-pip. רק אם החיבור ייחסם: במחשב עם אינטרנט מריצים `make_wheels_offline.bat` ומעתיקים את התיקייה `wheels` לשרת.

## שלב 4 – התקנת הדשבורד (פעם אחת)
לוחצים קליק ימני על **`install_server.bat`** ובוחרים *Run as administrator*. הקובץ:
1. יוצר סביבת Python (`.venv`) ומתקין את הספריות (pandas, fastapi, uvicorn, pykrige, geopandas, sqlalchemy...). הממשק עצמו מגיע בנוי בתיקייה `frontend\dist` שבריפו, ולכן לא צריך להתקין Node.js.
2. פותח את `config.ini` למילוי הסיסמה של `geomag_app`.
3. יוצר את הטבלאות (`db\schema.sql`) ונותן הרשאות.
4. מייבא את `Meas.xlsx`: כל הקריאות 2020-2026, הסדרה ההיסטורית 1984-2019, 167 נקודות ה-QGIS, רשתות GRID_KRIG והטולרנסים.
5. יוצר משימה מתוזמנת לגיבוי לילי בשעה 02:00. לא נפתח פורט ולא מוגדרת הפעלה אוטומטית.

ב-`config.ini` כדאי להגדיר גם `raw_folder`: התיקייה שבה עמוס שומר את קבצי המדידה לפי שנה ותאריך. התיקייה הזו מסונכרנת למסד.

## שלב 5 – הפעלה (עמוס, בדאבל-קליק. מומלץ קיצור דרך על שולחן העבודה)
`run_dashboard.bat` עושה שלושה דברים, לפי הסדר:
1. **גיבוי** של המסד לתיקייה `backups\`. זה בנוסף לגיבוי הלילי.
2. **סנכרון**: כל קובץ `.in` חדש בתיקיית המדידות נקרא, נבדק ונשמר במסד. קובץ עם חשד לשם שגוי (לא תואם לתיקייה, זהה לקובץ אחר וכו') **מעוכב** ולא נכנס עד שעמוס מאשר אותו בדשבורד. היומן נכתב לקובץ `logs_sync.txt`.
3. **פתיחת הדשבורד** בדפדפן. סוגרים את חלון ה-CMD כדי לעצור.

אפשר לסנכרן גם מתוך הדשבורד, במסך **קבצי שטח (.in)**. "סנכרון אוטומטי" עושה בדיוק את מה שה-bat עושה. "סריקת תיקיית המדידות" מציגה את הקבצים החדשים עם כל הבדיקות, ושם מאשרים ידנית קובץ מעוכב, אחרי תיקון תאריך אם צריך. שם גם מזינים תצפית ידנית ומחליטים אם קריאה נכללת בממוצע.

עדכון גרסה: `git pull` בתיקיית המערכת, ואז הפעלה מחדש של `run_dashboard.bat`. אם השתנה `backend\requirements.txt`, מריצים קודם `.venv\Scripts\pip install -r backend\requirements.txt`.

## גישה מהרשת הארגונית (שלב 8, אחרי אישור אבטחת מידע)
עד שלב 8 השרת **מסרב** לעלות על כתובת שאינה 127.0.0.1, ו-`open_to_org_network.bat` רק מציג הודעה. התהליך המתוכנן:
1. ב-`config.ini`, בסעיף `[auth]`: `mode = ldap`, `ldap_server` ו-`ldap_domain` (מקבלים מ-IT), ו-`allowed_users = amos, ...`. כך עמוס נכנס עם שם המשתמש והסיסמה הארגוניים שלו. חלופה: `mode = password` עם משתמש מקומי (`.venv\Scripts\python -m core.auth add amos`).
2. כמנהל: `open_to_org_network.bat 10.x.x.x/16`, עם טווח הרשת הארגונית. הקובץ מאזין לרשת ופותח את פורט 8501 בחומת האש רק לטווח הזה ורק בפרופיל Domain. הוא מסרב לרוץ אם לא הוגדרה כניסה.
3. הכתובת לעמוס: `http://geophyse1:8501`. החזרה למצב מקומי: `close_to_network.bat`.
4. מומלץ: לבקש מ-IT תעודת HTTPS ופרוקסי (IIS/ARR) מול הפורט. הסיסמה הארגונית עוברת בטופס הכניסה, ולכן ברשת עדיף להצפין.

הערה: רקע המפה (OpenStreetMap) נטען מהאינטרנט בדפדפן של השרת.

## שפה
בראש המסך יש מתג **עברית / English**. הבחירה נשמרת בדפדפן, והממשק כולו מתהפך לכיוון המתאים (RTL/LTR).

## עבודה שוטפת של עמוס (בלי Excel)
| פעולה | איפה בדשבורד |
|---|---|
| הגיעו קבצי מדידה מאבי/אלון | לשונית **קבצי מדידה גולמיים**: גוררים את 3 הקבצים (או ZIP של התיקייה), בודקים את האזהרות, ולוחצים **שמור במסד**. הקובץ המקורי נשמר במסד. |
| תצפית בודדת ידנית | **נתונים וניפוי** ← הוספת תצפית |
| פסילה או החזרה של קריאה | **נתונים וניפוי**: מסמנים או מבטלים את `use`. ההחלטה נשמרת במסד |
| דוח שנתי | **מוצר שנתי ודוח** |
| קובץ Excel בפורמט MEAS | **מסד נתונים** ← ייצוא (גיליון AVGyyyy לכל שנה) |

## QGIS
Layer → Add PostGIS Layer → חיבור `geophyse1 / geomag / geomag_read` →
`geomag.v_field_points_latest` (נקודות), `geomag.grid_node` (רשתות), `geomag.v_meas` (טבלת המדידות).

## גיבוי ושחזור
`backup_db.bat` רץ כל לילה וגם בכל הפעלה של הדשבורד. הגיבויים נשמרים בתיקייה `backups\`, וגיבויים בני יותר מ-30 יום נמחקים. מומלץ להעתיק את `backups\` גם לכונן רשת.
כדי שירוץ בלי סיסמה מוסיפים את השורה `localhost:5432:geomag:geomag_admin:PASSWORD` לקובץ `pgpass.conf`.
שחזור:
```bat
"C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U geomag_admin -d geomag --clean backups\geomag_YYYYMMDD.dump
```

## טבלאות (schema `geomag`)
| טבלה / תצוגה | תוכן |
|---|---|
| station | BGY, אמציה, חרמון, אילת |
| observation | כל קריאה (in1/in2/in3): זמן, D, מודד, שם קובץ, פסילה (`excluded` / `use_override`) |
| raw_set | כל קובץ `.in`: קריאות המטרה והמגנט, C, התוצאה, האזהרות, והקובץ המקורי |
| observer, import_batch | מודדים; תיעוד של כל ייבוא |
| historic_annual | הסדרה 1984-2019 (מצפה, סוכה, מודל) |
| observatory_series | נתונים רציפים של המצפה (לטעינה בהמשך) |
| field_point, field_measurement | שכבת ה-QGIS והמדידות בכל נקודה |
| grid_run, grid_node | GRID_KRIG ורשתות קריגינג, מודל ודלתא |
| gem_session, gem_reading | קבצי GEM |
| annual_product | הערך השנתי שפורסם |
| setting | הטולרנסים מגיליון "מידע כללי" |
| v_meas | תצוגה במבנה של גיליונות AVGyyyy |
| v_daily_mean, v_annual, v_field_points_latest | תצוגות מוכנות |

**נבדק:** על PostgreSQL 16 + PostGIS 3 (Linux, אותה גרסה). ייבוא MEAS הכניס 227 קריאות, 43 שורות היסטוריות, 167 נקודות ו-3 רשתות. ייבוא חוזר הכניס 0 שורות. שישה קבצי `.in` נקשרו לקריאות הקיימות בלי כפילויות.
את קבצי ה-bat לא הרצתי בפועל על Windows. סנכרון התיקייה וכניסה עם סיסמה נבדקו על Linux; LDAP לא נבדק, כי צריך את שרת ה-AD של מפ"י.
