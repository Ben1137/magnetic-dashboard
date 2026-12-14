// Navigation map. `stage` = the PR in which the page gets its real content.
import {
  IconCalculator, IconChartLine, IconFileImport, IconGauge, IconMap2, IconReportAnalytics,
  IconServer, IconTimeline, IconWaveSine,
} from "@tabler/icons-react";
import type { ComponentType } from "react";

export interface Section {
  path: string;
  label: string;
  icon: ComponentType<{ size?: number; stroke?: number }>;
  stage: number;
  planned: string[];
}

export const SECTIONS: Section[] = [
  { path: "/", label: "סקירה", icon: IconGauge, stage: 1, planned: [] },
  {
    path: "/calculators", label: "מחשבוני NOAA", icon: IconCalculator, stage: 2,
    planned: ["Magnetic Declination", "U.S. Historic Declination", "Magnetic Field (כל הרכיבים)", "Magnetic Field Component Grid", "Correct My Compass",
      "בחירת מודל: WMM-2025, WMMHR-2025, IGRF-14, WMM-2020 (חישוב מקומי, ללא אינטרנט)", "ייצוא Excel / PNG"],
  },
  {
    path: "/field-files", label: "קבצי שטח (.in)", icon: IconFileImport, stage: 3,
    planned: ["העלאת קבצי bgyDDMMYY.inN.xlsx וחישוב D", "בדיקת שמות קבצים מול תיקייה ותאריך", "סינון קריאות החורגות ב-1.5' מהיום",
      "סנכרון תיקיית השטח (כמו בהפעלה מה-bat)", "הזנה ועריכה של תצפית ידנית"],
  },
  {
    path: "/annual", label: "מוצר שנתי ובקרת איכות", icon: IconChartLine, stage: 4,
    planned: ["ממוצע שנתי וקצב שינוי", "סינון רעשים וחריגים (MAD / מגמה) עם החרגה ידנית", "טבלת AVG לכל שנה", "ייצוא קובץ Excel מעודכן בפורמט MEAS"],
  },
  {
    path: "/report", label: "דוח שנתי", icon: IconReportAnalytics, stage: 4,
    planned: ["דוח שנתי להדפסה (HTML/PDF)", "גרפים וטבלאות סיכום", "השוואה למודלים"],
  },
  {
    path: "/compare", label: "השוואות ומגמות", icon: IconTimeline, stage: 5,
    planned: ["היסטוריה 1984 ואילך מול מדידות עכשוויות", "מודל מול מדידה לאורך זמן", "התאמת מגמה (פולינום + עונתיות)", "תחנות שנסגרו: אילת, חרמון, אמציה"],
  },
  {
    path: "/map", label: "מפה, QGIS וקריגינג", icon: IconMap2, stage: 6,
    planned: ["טעינת שכבת QGIS (gpkg / shp / geojson / csv)", "בחירת נקודות והשוואה בין מדידות", "רשת קריגינג והפרש מודל־קריגינג", "ייצוא Excel / PNG / GeoTIFF"],
  },
  {
    path: "/gem", label: "מגנטומטר GEM", icon: IconWaveSine, stage: 7,
    planned: ["טעינת קבצי nT", "בדיקת סף 10 nT ≈ 1'", "סימון ימים מופרעים"],
  },
  { path: "/system", label: "מערכת", icon: IconServer, stage: 1, planned: [] },
];
