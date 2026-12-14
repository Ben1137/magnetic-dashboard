// Navigation map. `stage` = the PR in which the page gets its real content.
import {
  IconCalculator, IconChartLine, IconFileImport, IconGauge, IconMap2, IconReportAnalytics,
  IconServer, IconTimeline, IconWaveSine,
} from "@tabler/icons-react";
import type { ComponentType } from "react";

type T = [he: string, en: string];

export interface Section {
  path: string;
  label: T;
  icon: ComponentType<{ size?: number; stroke?: number }>;
  stage: number;
  done?: boolean;
  planned: T[];
}

export const SECTIONS: Section[] = [
  { path: "/", label: ["סקירה", "Overview"], icon: IconGauge, stage: 1, done: true, planned: [] },
  { path: "/calculators", label: ["מחשבוני NOAA", "NOAA calculators"], icon: IconCalculator, stage: 2, done: true, planned: [] },
  {
    path: "/field-files", label: ["קבצי שטח (.in)", "Field files (.in)"], icon: IconFileImport, stage: 3,
    planned: [
      ["העלאת קבצי bgyDDMMYY.inN.xlsx וחישוב D", "Upload bgyDDMMYY.inN.xlsx files and compute D"],
      ["בדיקת שמות קבצים מול תיקייה ותאריך", "Check file names against folder and date"],
      ["סינון קריאות החורגות ב-1.5' מהיום", "Exclude readings more than 1.5' off the day"],
      ["סנכרון תיקיית השטח (כמו בהפעלה מה-bat)", "Sync the field folder (as on .bat start-up)"],
      ["הזנה ועריכה של תצפית ידנית", "Manual observation entry and editing"],
    ],
  },
  {
    path: "/annual", label: ["מוצר שנתי ובקרת איכות", "Annual product & QC"], icon: IconChartLine, stage: 4,
    planned: [
      ["ממוצע שנתי וקצב שינוי", "Annual mean and rate of change"],
      ["סינון רעשים וחריגים (MAD / מגמה) עם החרגה ידנית", "Noise and outlier filtering (MAD / trend) with manual override"],
      ["טבלת AVG לכל שנה", "AVG table per year"],
      ["ייצוא קובץ Excel מעודכן בפורמט MEAS", "Export an updated Excel file in MEAS format"],
    ],
  },
  {
    path: "/report", label: ["דוח שנתי", "Annual report"], icon: IconReportAnalytics, stage: 4,
    planned: [
      ["דוח שנתי להדפסה (HTML/PDF)", "Printable annual report (HTML/PDF)"],
      ["גרפים וטבלאות סיכום", "Summary charts and tables"],
      ["השוואה למודלים", "Comparison with models"],
    ],
  },
  {
    path: "/compare", label: ["השוואות ומגמות", "Comparisons & trends"], icon: IconTimeline, stage: 5,
    planned: [
      ["היסטוריה 1984 ואילך מול מדידות עכשוויות", "History since 1984 vs current measurements"],
      ["מודל מול מדידה לאורך זמן", "Model vs measurement over time"],
      ["התאמת מגמה (פולינום + עונתיות)", "Trend fit (polynomial + seasonal)"],
      ["תחנות שנסגרו: אילת, חרמון, אמציה", "Closed stations: Eilat, Hermon, Amatzia"],
    ],
  },
  {
    path: "/map", label: ["מפה, QGIS וקריגינג", "Map, QGIS & kriging"], icon: IconMap2, stage: 6,
    planned: [
      ["טעינת שכבת QGIS (gpkg / shp / geojson / csv)", "Load a QGIS layer (gpkg / shp / geojson / csv)"],
      ["בחירת נקודות והשוואה בין מדידות", "Pick points and compare measurements"],
      ["רשת קריגינג והפרש מודל־קריגינג", "Kriging grid and model−kriging delta"],
      ["ייצוא Excel / PNG / GeoTIFF", "Export Excel / PNG / GeoTIFF"],
    ],
  },
  {
    path: "/gem", label: ["מגנטומטר GEM", "GEM magnetometer"], icon: IconWaveSine, stage: 7,
    planned: [
      ["טעינת קבצי nT", "Load nT files"],
      ["בדיקת סף 10 nT ≈ 1'", "10 nT ≈ 1' tolerance check"],
      ["סימון ימים מופרעים", "Flag disturbed days"],
    ],
  },
  { path: "/system", label: ["מערכת", "System"], icon: IconServer, stage: 1, done: true, planned: [] },
];
