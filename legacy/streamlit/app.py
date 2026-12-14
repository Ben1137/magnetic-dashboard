"""
מערכת דקלינציה מגנטית – המרכז למיפוי ישראל
Geomagnetic declination dashboard (Streamlit).  Run:  streamlit run app.py
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "..", "backend"))

import datetime as dt
import io
import os

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import analysis as A
from core import export as X
from core import gem as G
from core import config as CFG
from core import db as DB
from core import spatial as S
from core.meas_loader import BGY, OBS_COLUMNS, MeasData, load_workbook, merge_obs
from geomag import engine as E

st.set_page_config(page_title="מערכת דקלינציה מגנטית – מפ\"י", page_icon="🧭", layout="wide")

st.markdown("""
<style>
html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {direction: rtl; text-align: right;}
[data-testid="stMarkdownContainer"] {direction: rtl; text-align: right;}
.stTabs [data-baseweb="tab-list"] {flex-wrap: wrap; gap: 2px;}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {direction: ltr !important; unicode-bidi: isolate; text-align: right;}
[data-testid="stMetricDelta"] div {direction: ltr; unicode-bidi: isolate;}
.js-plotly-plot, .stDataFrame, [data-testid="stTable"], code, pre {direction: ltr; text-align: left;}
div[data-testid="stNumberInput"] input, div[data-testid="stTextInput"] input {direction: ltr;}
.small {font-size: 0.85rem; color: #666;}
</style>""", unsafe_allow_html=True)

# =============================================================================== login
from core import auth as AUTH

if AUTH.settings()["mode"] != "none" and not st.session_state.get("user"):
    st.title("🧭 מערכת דקלינציה מגנטית – כניסה")
    with st.form("login"):
        u = st.text_input("שם משתמש" + (" ארגוני" if AUTH.settings()["mode"] == "ldap" else ""))
        p_ = st.text_input("סיסמה", type="password")
        if st.form_submit_button("כניסה", type="primary"):
            ok, msg = AUTH.check(u, p_)
            if ok:
                st.session_state.user = u
                st.rerun()
            st.error(msg)
    st.stop()

DEFAULT_MEAS = CFG.meas_path() or os.path.join(os.path.dirname(__file__), "..", "Meas.xlsx")
MODEL_KEYS = list(E.MODEL_INFO)
MODEL_LABELS = {k: v["label"] for k, v in E.MODEL_INFO.items()}
ss = st.session_state


# =============================================================================== data loading
@st.cache_data(show_spinner="קורא את קובץ המדידות…")
def _load_bytes(data: bytes, name: str) -> MeasData:
    return load_workbook(data, name)


@st.cache_data(show_spinner=False)
def c_model_series(lat, lon, h, t0, t1, m, step):
    return A.model_series(lat, lon, h, t0, t1, m, step)


@st.cache_data(show_spinner=False)
def c_model_vs(daily_, lat, lon, h, models=("WMMHR", "WMM", "IGRF")):
    return A.model_vs_measured(daily_, lat, lon, h, models)


@st.cache_data(show_spinner=False)
def c_point(lat, lon, h, date, model, ref="msl"):
    return E.point(lat, lon, h, date, model, ref)


@st.cache_data(show_spinner=False)
def c_compute_D(lats, lons, date, model):
    return E.compute(np.array(lats), np.array(lons), 0, date, model)["D"]


@st.cache_data(show_spinner="מחשב רשת מודל…")
def c_model_grid(glon, glat, date, model, comp, h=0.0):
    return S.model_grid(np.array(glon), np.array(glat), date, model, comp, h)


def model_select(key, default="WMMHR", date_year=None, label="מודל"):
    opts = MODEL_KEYS
    k = st.radio(label, opts, index=opts.index(default), format_func=lambda m: MODEL_LABELS[m], key=key, horizontal=True)
    if date_year is not None:
        info = E.MODEL_INFO[k]
        if not (info["start"] <= date_year <= info["end"]):
            st.warning(f"התאריך מחוץ לטווח התקף של {k} ({info['start']:.0f}-{info['end']:.0f}) – התוצאה היא אקסטרפולציה.")
    return k


def latlon_input(key, lat0=BGY["lat"], lon0=BGY["lon"], with_alt=False):
    """Location input like NOAA (lat/lon N/S E/W) + ITM + pick from known places."""
    places = {"בר גיורא (BGY)": (BGY["lat"], BGY["lon"], BGY["h_km"])}
    if not ss.md.stations.empty:
        for _, r in ss.md.stations.iterrows():
            places[f"מצפה {r['code']}"] = (r["lat"], r["lon"], r["h_km"] or 0)
    if "points_layer" in ss and ss.points_layer is not None:
        for _, r in ss.points_layer.head(400).iterrows():
            places[f"נקודה: {r.get('name', '')} #{r.get('number', '')}"] = (r["lat"], r["lon"], 0)
    mode = st.radio("הזנת מיקום", ["מקום מוכר", "קו רוחב/אורך", "רשת ישראל (ITM)"], horizontal=True, key=key + "_mode")
    alt = 0.0
    if mode == "מקום מוכר":
        p = st.selectbox("מקום", list(places), key=key + "_place")
        lat, lon, alt = places[p]
        st.caption(f"Lat {lat:.6f}  Lon {lon:.6f}")
    elif mode == "קו רוחב/אורך":
        c1, c2, c3, c4 = st.columns([3, 1, 3, 1])
        lat_t = c1.text_input("Latitude (עשרוני או ° ' \")", f"{lat0:.6f}", key=key + "_lat")
        ns = c2.radio(" ", ["N", "S"], key=key + "_ns")
        lon_t = c3.text_input("Longitude", f"{lon0:.6f}", key=key + "_lon")
        ew = c4.radio("  ", ["E", "W"], key=key + "_ew")
        try:
            lat = abs(E.parse_angle(lat_t)) * (1 if ns == "N" else -1)
            lon = abs(E.parse_angle(lon_t)) * (1 if ew == "E" else -1)
        except ValueError:
            st.error("ערך קואורדינטה לא תקין"); st.stop()
    else:
        c1, c2 = st.columns(2)
        e = c1.number_input("East (ITM)", value=float(BGY["itm_e"]), step=10.0, key=key + "_e")
        n = c2.number_input("North (ITM)", value=float(BGY["itm_n"]), step=10.0, key=key + "_n")
        lat, lon = S.itm_to_wgs(e, n); lat, lon = float(lat), float(lon)
        st.caption(f"→ Lat {lat:.6f}  Lon {lon:.6f}")
    if with_alt:
        c1, c2, c3 = st.columns(3)
        ref = c1.radio("גובה", ["פני הים (MSL)", "אליפסואיד (GPS)"], key=key + "_ref", horizontal=True)
        unit = c3.selectbox("יחידות", ["מטר", "ק\"מ", "רגל"], key=key + "_unit")
        f = {"מטר": 1000.0, "ק\"מ": 1.0, "רגל": 3280.84}[unit]
        h = c2.number_input("ערך", value=float(alt) * f, key=key + "_h")
        return lat, lon, h / f, ("msl" if ref.startswith("פני") else "ellipsoid")
    return lat, lon, float(alt or 0), "msl"


def date_input(label, key, default=None):
    return st.date_input(label, value=default or dt.date.today(), min_value=dt.date(1900, 1, 1),
                         max_value=dt.date(2030, 12, 31), key=key, format="DD/MM/YYYY")


def dl_buttons(df: pd.DataFrame, name: str, key: str, charts=None):
    c1, c2 = st.columns(2)
    c1.download_button("⬇️ Excel", X.to_excel({name: df}, charts=charts), f"{name}.xlsx", key=key + "_x",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("⬇️ CSV", X._clean(df).to_csv(index=False).encode("utf-8-sig"), f"{name}.csv", key=key + "_c", mime="text/csv")


# =============================================================================== database helpers
@st.cache_resource(show_spinner=False)
def _engine(url):
    return DB.engine_from(url)


def get_engine():
    return _engine(CFG.db_url())


def reload_db():
    ss.md = DB.read_all(get_engine())
    ss.obs_all = ss.md.obs.copy()
    ss.added_obs = pd.DataFrame(columns=OBS_COLUMNS)
    ss._src_key = "db"


# =============================================================================== sidebar
with st.sidebar:
    st.title("🧭 דקלינציה מגנטית")
    st.caption("המרכז למיפוי ישראל – תחנת בר גיורא (BGY)")
    st.subheader("1. מקור נתונים")
    has_db = CFG.db_url() is not None
    src = st.radio("מקור", ["PostgreSQL (מסד ראשי)", "קובץ MEAS בלבד (ללא מסד)"], index=0 if has_db else 1,
                   label_visibility="collapsed", key="src_mode")
    ss.db_mode = src.startswith("PostgreSQL")
    if ss.db_mode:
        if not has_db:
            st.error("לא הוגדר חיבור למסד (config.ini). הרץ setup_server.bat או עבור למצב קובץ.")
            st.stop()
        if "md" not in ss or ss.get("_src_key") != "db":
            try:
                reload_db()
            except Exception as ex:
                st.error(f"אין חיבור למסד: {ex}")
                st.stop()
        st.success(f"מחובר למסד – {len(ss.obs_all)} קריאות")
        if st.button("🔄 רענון מהמסד"):
            reload_db(); st.rerun()
    else:
        up = st.file_uploader("קובץ MEAS.xlsx", type=["xlsx", "xlsm"], key="meas_up")
        if up is not None:
            data, name = up.getvalue(), up.name
        elif DEFAULT_MEAS and os.path.exists(DEFAULT_MEAS):
            data, name = open(DEFAULT_MEAS, "rb").read(), os.path.basename(DEFAULT_MEAS)
            st.caption(f"נטען קובץ ברירת מחדל: {name}")
        else:
            data = None
        if data is not None and ss.get("_src_key") != (name, len(data)):
            ss.md = _load_bytes(data, name)
            ss.obs_all = ss.md.obs.copy()
            ss.meas_bytes, ss.meas_name = data, name
            ss._src_key = (name, len(data))
            ss.added_obs = pd.DataFrame(columns=OBS_COLUMNS)

    st.subheader("2. קבצי Excel/CSV נוספים")
    extra = st.file_uploader("מדידות נוספות (נמזגים, כפילויות מדולגות)", type=["xlsx", "xlsm", "csv"],
                             accept_multiple_files=True, key="extra_up")
    if extra and "md" in ss:
        for f in extra:
            k = ("extra", f.name, f.size)
            if k in ss.get("_merged", set()):
                continue
            md2 = _load_bytes(f.getvalue(), f.name)
            if ss.db_mode:
                eng = get_engine()
                res = DB.import_meas_workbook(eng, md2, f.name)
                reload_db()
                st.success(f"{f.name}: נכתבו למסד {res['readings']} קריאות חדשות")
            else:
                ss.obs_all, n_new = merge_obs(ss.obs_all, md2.obs)
                ss.added_obs = pd.concat([ss.added_obs, md2.obs.tail(n_new)], ignore_index=True) if n_new else ss.added_obs
                if not md2.points.empty:
                    ss.md.points = pd.concat([ss.md.points, md2.points], ignore_index=True)
                st.success(f"{f.name}: {len(md2.obs)} קריאות, {n_new} חדשות נוספו")
            ss.setdefault("_merged", set()).add(k)

    st.subheader("3. ניפוי רעשים")
    method = st.selectbox("שיטת זיהוי חריגים", ["mad", "trend", "none"],
                          format_func={"mad": "חציון נע + MAD (מומלץ)", "trend": "שארית ממגמה שנתית", "none": "ללא"}.get)
    kz = st.slider("סף |z| (סטיות תקן חסינות)", 2.0, 6.0, 3.5, 0.5)
    win = st.slider("חלון חציון נע [ימים]", 30, 365, 120, 15)
    if "md" in ss:
        tol = A.tolerances_from_sheet(ss.md.tolerances)
    else:
        tol = dict(A.DEFAULT_TOL)
    dd_tol = st.number_input("פיזור מותר בין קריאות באותו יום [°]", value=float(tol["DAILY_DELTA"]), step=0.005, format="%.3f")
    st.caption(f"= {dd_tol*60:.1f} דקות קשת (מגיליון 'מידע כללי')")

    st.subheader("4. תחנה")
    st_lat = st.number_input("Lat", value=BGY["lat"], format="%.6f")
    st_lon = st.number_input("Lon", value=BGY["lon"], format="%.6f")
    st_h = st.number_input("גובה [ק\"מ]", value=BGY["h_km"], format="%.3f")

if "md" not in ss:
    st.info("טען קובץ MEAS.xlsx מהסרגל הצדי כדי להתחיל.")
    st.stop()

md: MeasData = ss.md
flags = ss.get("manual_flags", {})
obs = A.flag_outliers(ss.obs_all, method=method, k=kz, window_days=win, daily_delta=dd_tol)
# manual decisions stored in the database (use_override) win over the automatic QC
if "use_override" in obs:
    ov = obs["use_override"].notna()
    obs.loc[ov, "use"] = obs.loc[ov, "use_override"].astype(bool)
    obs.loc[ov & ~obs["use"], "flag_reason"] = obs.loc[ov & ~obs["use"], "flag_reason"].where(obs.loc[ov & ~obs["use"], "flag_reason"] != "", "נפסל ידנית")
# manual overrides from the data editor in file mode (key = file_id|datetime)
if flags:
    keyser = pd.Series([f"{a}|{b}" for a, b in zip(obs["file_id"], obs["datetime"])], index=obs.index)
    for k, v in flags.items():
        obs.loc[keyser == k, "use"] = v
daily = A.daily_means(obs)
annual = A.annual_product(daily)

# =============================================================================== tabs
tabs = st.tabs(["🏠 סקירה", "📥 קבצי מדידה גולמיים", "📅 מוצר שנתי ודוח", "🧹 נתונים וניפוי", "📈 השוואות ומגמות", "🗺️ מפה ונקודות",
                "🧮 קריגינג ודלתא", "🧲 GEM", "🧭 מחשבונים (NOAA)", "🗄️ מסד נתונים", "ℹ️ עזרה"])

# ------------------------------------------------------------------------------- overview
with tabs[0]:
    if annual.empty:
        st.warning("לא נמצאו מדידות.")
    else:
        last = annual.iloc[-1]
        prev_full = annual[annual["year"] < last["year"]].iloc[-1] if len(annual) > 1 else last
        c = st.columns(5)
        c[0].metric(f"D ממוצע {int(last['year'])}", f"{last['D_mean']:.4f}°", f"{last['rate_prev_arcmin']:+.1f}' מול {int(last['year'])-1}")
        c[1].metric("D [° ' \"]", last["D_dms"])
        c[2].metric(f"D ממוצע {int(prev_full['year'])}", f"{prev_full['D_mean']:.4f}°", f"{prev_full['rate_prev_arcmin']:+.1f}'/שנה")
        c[3].metric("מדידה אחרונה", f"{obs['date'].max():%d/%m/%Y}", f"{daily.iloc[-1]['D_dd']:.4f}°")
        nm = c_point(st_lat, st_lon, st_h, dt.date.today(), "WMMHR")
        c[4].metric("WMMHR היום", f"{nm['D']:.3f}°", f"{(nm['D']-last['D_mean'])*60:+.1f}' מול מדוד", delta_color="off")

        show_models = st.multiselect("הצג מודלים על הגרף", MODEL_KEYS, default=["WMMHR", "IGRF"], format_func=lambda m: m)
        fig = go.Figure()
        u = obs[obs["use"]]; bad = obs[~obs["use"]]
        fig.add_scatter(x=u["datetime"], y=u["D_dd"], mode="markers", name="קריאות", marker=dict(size=5, color="#9ecae1"))
        fig.add_scatter(x=daily["date"], y=daily["D_dd"], mode="markers+lines", name="ממוצע יומי",
                        marker=dict(size=6, color="#1f77b4"), line=dict(width=0.6))
        if not bad.empty:
            fig.add_scatter(x=bad["datetime"], y=bad["D_dd"], mode="markers", name="נפסל / חריג",
                            marker=dict(size=9, color="red", symbol="x"), text=bad["flag_reason"], hovertemplate="%{x}<br>%{y:.4f}°<br>%{text}")
        for _, r in annual.iterrows():
            fig.add_shape(type="line", x0=f"{int(r['year'])}-01-01", x1=f"{int(r['year'])}-12-31", y0=r["D_mean"], y1=r["D_mean"], line=dict(color="red", width=3))
        fig.add_scatter(x=[None], y=[None], mode="lines", line=dict(color="red", width=3), name="ממוצע שנתי")
        t0, t1 = daily["decimal_year"].min(), daily["decimal_year"].max() + 0.3
        for m in show_models:
            ms = c_model_series(st_lat, st_lon, st_h, t0, t1, m, step=1 / 12)
            if not ms.empty:
                ms["date"] = pd.to_datetime([f"{int(t)}-01-01" for t in ms["decimal_year"]]) + pd.to_timedelta((ms["decimal_year"] % 1) * 365.25, unit="D")
                fig.add_scatter(x=ms["date"], y=ms["D"], mode="lines", name=f"מודל {m}", line=dict(dash="dot"))
        fig.update_layout(height=520, yaxis_title="דקלינציה [° מזרח]", legend=dict(orientation="h", y=-0.15),
                          margin=dict(l=10, r=10, t=30, b=10), title="דקלינציה מגנטית – בר גיורא")
        st.plotly_chart(fig, width="stretch")
        st.caption("לחצן המצלמה בפינת הגרף שומר PNG. ניתן להגדיל אזור בגרירה.")
        if md.issues:
            with st.expander(f"⚠️ ממצאי איכות נתונים בקובץ ({len(md.issues)})"):
                for i in md.issues:
                    st.write("• " + i)

# ------------------------------------------------------------------------------- raw .in files
with tabs[1]:
    from core import raw_import as R
    st.subheader("טעינת קבצי מדידה גולמיים מהסוכה (bgyDDMMYY.inN.xlsx)")
    st.caption("אפשר לגרור כמה קבצים, או ZIP של מבנה התיקיות (שנה/תאריך). הדקלינציה מחושבת בדיוק לפי הנוסחה בקובץ "
               "(C-(A-B) עם mod 10) ובנוסף בחישוב עצמאי לבקרה. הקבצים מכילים רק שעות – התאריך נלקח משם הקובץ/התיקייה ונבדק.")
    if ss.db_mode and CFG.raw_folder():
        cs1, cs2 = st.columns([3, 1])
        cs1.info(f"סנכרון אוטומטי מתיקיית המדידות: {CFG.raw_folder()}")
        if cs2.button("🔄 סנכרן תיקייה עכשיו"):
            from core.sync import sync_folder
            lines = []
            res = sync_folder(get_engine(), CFG.raw_folder(), log=lines.append)
            reload_db()
            st.success(f"{res['new_files']} קבצים חדשים נשמרו, {res['new_readings']} קריאות חדשות" +
                       (f"; {res['held']} קבצים עוכבו לבדיקה ידנית (העלה אותם כאן למטה)" if res.get("held") else ""))
            with st.expander("יומן סנכרון"):
                st.code("\n".join(lines))
    c1, c2, c3 = st.columns([3, 1, 1])
    rf = c1.file_uploader("קבצי .in (xlsx) או ZIP", type=["xlsx", "xlsm", "zip"], accept_multiple_files=True, key="raw_up")
    robs = c2.selectbox("מודד", ["", "Avi", "Alon", "Amos"], key="raw_obs")
    rtol = c3.number_input("סף חריגה מחציון היום [']", value=1.5, step=0.25, key="raw_tol")
    if rf:
        raw = R.read_uploads([(f.name, f.getvalue()) for f in rf])
        raw = R.assign_dates(raw, ss.obs_all, outlier_arcmin=rtol)
        nwarn = int((raw["warnings_text"].str.len() > 0).sum())
        m = st.columns(4)
        m[0].metric("קבצים", len(raw)); m[1].metric("תאריכים", raw["date"].nunique())
        m[2].metric("עם הערות", nwarn); m[3].metric("חדשים (לא ב-MEAS)", int((raw["status"] == "חדש").sum() + raw["status"].astype(str).str.startswith("תאריך קיים").sum()))
        show = raw[["file", "folder", "date", "t_first", "reading", "D_dd", "dev_arcmin", "use", "status", "warnings_text"]].copy()
        show["D_dms"] = raw["D_dd"].apply(lambda x: E.fmt_dms(x, 1) if pd.notna(x) else "")
        st.dataframe(show, hide_index=True, width="stretch",
                     column_config={"D_dd": st.column_config.NumberColumn("D [°]", format="%.5f"),
                                    "dev_arcmin": st.column_config.NumberColumn("סטייה מחציון היום [']", format="%+.2f"),
                                    "warnings_text": st.column_config.TextColumn("הערות / אזהרות", width="large")})
        st.write("**ממוצע יומי (ללא קריאות חריגות):**")
        st.dataframe(R.daily_summary(raw).round(5), hide_index=True, width="stretch")
        with st.expander("פרטי החישוב לכל קובץ (קריאות מטרה, מגנט, A, B, C)"):
            st.dataframe(raw.drop(columns=["warnings", "name_parts"], errors="ignore").round(6), hide_index=True, width="stretch")
        c1, c2 = st.columns(2)
        newmask = ~raw["status"].astype(str).str.startswith("קיים")
        if c1.button("💾 שמור את הקבצים במסד" if ss.db_mode else "➕ הוסף את התצפיות החדשות לנתונים", type="primary"):
            if ss.db_mode:
                keep = ~raw["status"].astype(str).str.startswith("קיים ב-MEAS בשם")  # renamed twin -> would duplicate
                n_new = DB.insert_raw_sets(get_engine(), raw[keep], {f.name: f.getvalue() for f in rf}, robs or None)
                reload_db()
                st.success(f"נשמרו במסד {n_new} קריאות חדשות; כל הקבצים המקוריים והקריאות הגולמיות נשמרו בטבלת raw_set.")
            else:
                new = R.to_obs(raw[newmask], robs or None)
                ss.obs_all, n_new = merge_obs(ss.obs_all, new)
                ss.added_obs = pd.concat([ss.added_obs, new], ignore_index=True)
                st.success(f"נוספו {n_new} קריאות. הן יופיעו בכל הלשוניות ובקובץ הייצוא (גיליון NEW_FOR_AVG).")
        c2.download_button("⬇️ טבלת בדיקה Excel", X.to_excel({"raw_files": raw.drop(columns=["warnings", "name_parts"], errors="ignore"),
                                                           "daily": R.daily_summary(raw), "for_AVG_sheet": X.avg_sheet_rows(R.to_obs(raw, robs or None))}),
                           "raw_import_check.xlsx")

# ------------------------------------------------------------------------------- annual product + report
with tabs[2]:
    st.subheader("המוצר השנתי: דקלינציה ממוצעת וקצב שינוי")
    st.caption("ממוצע שנתי = ממוצע של הממוצעים היומיים לאחר ניפוי. קצב שינוי = הפרש בין ממוצעים שנתיים עוקבים (בדקות קשת). "
               "מוצגים גם שיפוע רגרסיה תוך-שנתי ושיפוע 3 שנים אחרונות.")
    show = annual.copy()
    show["D_mean"] = show["D_mean"].round(5)
    cols = {"year": "שנה", "D_mean": "D ממוצע [°]", "D_dms": "D [° ' \"]", "D_dm": "לפרסום", "n_days": "ימי מדידה",
            "n_readings": "קריאות", "D_std": "ס\"ת [°]", "sem_arcmin": "שגיאת ממוצע [']", "rate_prev_arcmin": "שינוי שנתי [']",
            "rate_fit_arcmin": "שיפוע תוך-שנתי [']", "rate_3y_arcmin": "שיפוע 3 שנים [']", "first": "ראשונה", "last": "אחרונה"}
    st.dataframe(show[list(cols)].rename(columns=cols).style.format(precision=4), width="stretch", hide_index=True)
    allv = A.merge_official_history(annual, md.history)
    c1, c2 = st.columns(2)
    with c1:
        f2 = go.Figure()
        f2.add_scatter(x=allv["year"], y=allv["D_mean"], mode="lines+markers", name="D שנתי", marker=dict(color="red"))
        f2.update_layout(height=380, title="ממוצע שנתי (כולל סדרה היסטורית 1984-2019)", yaxis_title="°")
        st.plotly_chart(f2, width="stretch")
    with c2:
        f3 = px.bar(allv, x="year", y="rate_prev_arcmin", color="source", title="קצב שינוי שנתי [דקות קשת/שנה]")
        f3.update_layout(height=380, legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(f3, width="stretch")
    dl_buttons(show, "annual_product", "ann", charts={"annual_product": ("year", ["D_mean"], "Annual mean declination")})

    st.divider()
    st.subheader("📄 הפקת דוח שנתי")
    years = annual["year"].tolist()
    c1, c2 = st.columns([1, 3])
    ry = c1.selectbox("שנת הדוח", years[::-1])
    notes = c2.text_area("הערות לדוח", "")
    if st.button("הפק דוח", type="primary"):
        with st.spinner("מפיק…"):
            mid = ry + 0.5
            mrows = []
            yr = annual[annual["year"] == ry].iloc[0]
            for m in ("WMMHR", "WMM", "IGRF", "WMM2020"):
                info = E.MODEL_INFO[m]
                if info["start"] <= mid <= info["end"]:
                    p = E.point(st_lat, st_lon, st_h, mid, m)
                    mrows.append(dict(model=m, D=p["D"], delta=p["D"] - yr["D_mean"], uD=p["uD"]))
            dsel = daily[daily["year"].between(ry - 4, ry)]
            asel = annual[annual["year"].between(ry - 4, ry)]
            tr = A.fit_trend(dsel, 1, 1)
            mv = c_model_vs(dsel, st_lat, st_lon, st_h, ("WMMHR", "IGRF"))
            figs = [X.fig_png(X.fig_timeseries(dsel, asel, tr, mv, f"BGY declination {ry-4}-{ry}")),
                    X.fig_png(X.fig_annual(allv))]
            flagged = obs[(~obs["use"]) & (obs["year"] == ry)]
            html = X.annual_report_html(ry, annual, daily, figs, mrows, flagged, notes)
            ss.report = (ry, html, figs)
    if "report" in ss:
        ry_, html, figs = ss.report
        c1, c2, c3 = st.columns(3)
        c1.download_button("⬇️ דוח HTML (להדפסה כ-PDF)", html.encode("utf-8"), f"declination_report_{ry_}.html", "text/html")
        c2.download_button("⬇️ גרף סדרה PNG", figs[0], f"bgy_timeseries_{ry_}.png", "image/png")
        xl = X.to_excel({"annual": annual, "daily": daily, "readings": obs.drop(columns=["resid"], errors="ignore")},
                        charts={"daily": ("decimal_year", ["D_dd"], "Daily mean declination")})
        c3.download_button("⬇️ נספח Excel", xl, f"declination_annex_{ry_}.xlsx")
        st.components.v1.html(html, height=900, scrolling=True)  # preview

# ------------------------------------------------------------------------------- data & QC
with tabs[3]:
    st.subheader("כל הקריאות + סימון חריגים")
    st.caption("עמודת 'use' ניתנת לעריכה: בטל סימון כדי לפסול קריאה ידנית, או סמן כדי להחזיר קריאה שסומנה אוטומטית.")
    view = obs[["datetime", "D_dd", "D_d", "D_m", "D_s", "observer", "file_id", "source_sheet", "day_spread", "z", "flag_reason", "note", "use"]].copy()
    yf = st.multiselect("סנן שנים", sorted(obs["year"].unique()), default=sorted(obs["year"].unique())[-2:])
    view = view[obs["year"].isin(yf)]
    ed = st.data_editor(view, width="stretch", hide_index=True, height=420,
                        disabled=[c for c in view.columns if c != "use"],
                        column_config={"use": st.column_config.CheckboxColumn("use"), "D_dd": st.column_config.NumberColumn(format="%.5f"),
                                       "z": st.column_config.NumberColumn(format="%.1f"), "day_spread": st.column_config.NumberColumn(format="%.4f")})
    changed = ed["use"] != view["use"]
    if changed.any():
        if ss.db_mode:
            for i in ed[changed].index:
                DB.set_use_override(get_engine(), int(obs.loc[i, "obs_id"]), bool(ed.loc[i, "use"]))
            reload_db()
        else:
            mf = ss.setdefault("manual_flags", {})
            for i in ed[changed].index:
                mf[f"{obs.loc[i, 'file_id']}|{obs.loc[i, 'datetime']}"] = bool(ed.loc[i, "use"])
        st.rerun()
    st.caption(f"{int((~obs['use']).sum())} קריאות לא בשימוש מתוך {len(obs)}")

    st.divider()
    st.subheader("➕ הוספת תצפית חדשה (במקום הקלדה ידנית ל-MEAS)")
    with st.form("new_obs"):
        c = st.columns(6)
        nd = c[0].date_input("תאריך", dt.date.today(), format="DD/MM/YYYY")
        nt = c[1].time_input("שעה", dt.time(6, 30))
        ndeg = c[2].number_input("מעלות", value=4, step=1)
        nmin = c[3].number_input("דקות", value=40, step=1, min_value=0, max_value=59)
        nsec = c[4].number_input("שניות", value=0.0, step=1.0, min_value=0.0, max_value=59.99)
        nrd = c[5].selectbox("קריאה", [1, 2, 3, 4, 5, 6])
        c = st.columns(3)
        nobs = c[0].text_input("מודד", "Avi")
        nfile = c[1].text_input("שם קובץ (ריק = אוטומטי)", "")
        nnote = c[2].text_input("הערה", "")
        if st.form_submit_button("הוסף"):
            ts = pd.Timestamp(dt.datetime.combine(nd, nt))
            ddv = ndeg + nmin / 60 + nsec / 3600
            fid = nfile or f"bgy{nd:%d%m%y}in{nrd}"
            from core.meas_loader import _row_obs
            row = pd.DataFrame([_row_obs("BGY", ts, ddv, observer=nobs, file_id=fid, reading=nrd, note=nnote or None,
                                         excluded=bool(nnote and "exclud" in nnote.lower()), src_file="dashboard", sheet="manual")])
            if ss.db_mode:
                DB.upsert_observations(get_engine(), row, "dashboard (manual)")
                reload_db()
            else:
                ss.obs_all, n_new = merge_obs(ss.obs_all, row)
                ss.added_obs = pd.concat([ss.added_obs, row], ignore_index=True)
            st.success(f"נוספה תצפית {fid}: {ddv:.5f}°")
            st.rerun()
    if not ss.added_obs.empty:
        st.write("תצפיות שנוספו בסשן הזה:")
        st.dataframe(X.avg_sheet_rows(ss.added_obs), hide_index=True, width="stretch")

    st.divider()
    st.subheader("💾 ייצוא קובץ מעודכן")
    st.caption("נוצר קובץ Excel חדש (לא דורס את MEAS המקורי): גיליון ALL_READINGS עם כל הקריאות (ישנות+חדשות), DAILY, ANNUAL, "
               "וגיליון NEW_FOR_AVG בפורמט של AVG2026 להעתקה. ")
    sheets = {"ALL_READINGS": obs.drop(columns=["resid"], errors="ignore"), "DAILY": daily, "ANNUAL": annual,
              "NEW_FOR_AVG": X.avg_sheet_rows(ss.added_obs) if not ss.added_obs.empty else pd.DataFrame({"info": ["אין תצפיות חדשות"]}),
              "HISTORY_1984_2019": md.history, "QC_FLAGGED": obs[~obs["use"]]}
    st.download_button("⬇️ MEAS_updated.xlsx", X.to_excel(sheets, charts={"DAILY": ("decimal_year", ["D_dd"], "BGY daily mean declination")}),
                       f"MEAS_updated_{dt.date.today():%Y%m%d}.xlsx", type="primary")
    if not ss.db_mode and "meas_bytes" in ss and st.checkbox("הוסף את התצפיות החדשות ישירות לעותק של קובץ MEAS המקורי (גיליון AVG של השנה)"):
        st.warning("openpyxl לא שומר sparklines ותרשימים מסוימים בקובץ המקורי. לכן נוצר עותק – שמור את המקור כגיבוי.")
        if st.button("צור עותק MEAS עם התצפיות") and not ss.added_obs.empty:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(ss.meas_bytes))
            for y, g in ss.added_obs.groupby("year"):
                name = f"AVG{y}"
                ws = wb[name] if name in wb.sheetnames else wb.create_sheet(name)
                last = max([r for r in range(1, ws.max_row + 1) if ws.cell(r, 2).value], default=3)
                for i, (_, r) in enumerate(g.sort_values("datetime").iterrows(), start=1):
                    rr = last + i
                    ws.cell(rr, 1, (ws.cell(last, 1).value or 0) + i if isinstance(ws.cell(last, 1).value, (int, float)) else i)
                    ws.cell(rr, 2, r["file_id"]); ws.cell(rr, 3, r["date"].to_pydatetime()); ws.cell(rr, 3).number_format = "dd/mm/yyyy"
                    ws.cell(rr, 5, int(r["D_d"])); ws.cell(rr, 6, int(r["D_m"])); ws.cell(rr, 7, float(r["D_s"]))
                    ws.cell(rr, 8, f"=E{rr}+F{rr}/60+G{rr}/3600"); ws.cell(rr, 13, r["observer"]); ws.cell(rr, 14, r["note"])
            b = io.BytesIO(); wb.save(b)
            st.download_button("⬇️ MEAS_with_new_obs.xlsx", b.getvalue(), "MEAS_with_new_obs.xlsx")

# ------------------------------------------------------------------------------- comparisons / trends
with tabs[4]:
    sub = st.tabs(["שנה מול שנה", "מגמה ועונתיות", "מודל מול מדוד", "השוואת תקופות", "היסטורי מול עדכני"])
    with sub[0]:
        d = daily.copy(); d["doy"] = d["date"].dt.dayofyear
        ysel = st.multiselect("שנים", sorted(d["year"].unique()), default=sorted(d["year"].unique())[-4:], key="yoy")
        rel = st.checkbox("הצג ביחס לממוצע השנתי (דקות קשת)")
        d = d[d["year"].isin(ysel)]
        if rel:
            d = d.merge(annual[["year", "D_mean"]], on="year"); d["val"] = (d["D_dd"] - d["D_mean"]) * 60
        else:
            d["val"] = d["D_dd"]
        f = px.line(d, x="doy", y="val", color=d["year"].astype(str), markers=True, labels={"doy": "יום בשנה", "val": "דקות קשת" if rel else "D [°]", "color": "שנה"})
        f.update_layout(height=480); st.plotly_chart(f, width="stretch")
    with sub[1]:
        c1, c2, c3 = st.columns(3)
        deg = c1.selectbox("דרגת פולינום (מגמה רב-שנתית)", [1, 2, 3], index=1)
        har = c2.selectbox("מספר הרמוניות עונתיות", [0, 1, 2, 3], index=1)
        yr0 = c3.selectbox("משנה", sorted(daily["year"].unique()), index=0)
        dd = daily[daily["year"] >= yr0]
        tr = A.fit_trend(dd, deg, har)
        if tr:
            m = st.columns(3)
            m[0].metric("קצב שינוי בסוף התקופה", f"{tr['rate_end']:+.2f}'/שנה")
            m[1].metric("משרעת עונתית", ", ".join(f"{a:.2f}'" for a in tr["seasonal_amp_arcmin"]) or "-")
            m[2].metric("RMS שארית", f"{tr['rms_arcmin']:.2f}'")
            tt = np.linspace(dd["decimal_year"].min(), dd["decimal_year"].max() + 0.5, 800)
            dts = pd.to_datetime([f"{int(t)}-01-01" for t in tt]) + pd.to_timedelta((tt % 1) * 365.25, unit="D")
            f = go.Figure()
            f.add_scatter(x=dd["date"], y=dd["D_dd"], mode="markers", name="ממוצע יומי")
            f.add_scatter(x=dts, y=tr["predict"](tt), mode="lines", name="מודל מגמה+עונתיות (כולל חצי שנה קדימה)")
            f.update_layout(height=450); st.plotly_chart(f, width="stretch")
            f = px.scatter(x=dd["date"], y=tr["resid"] * 60, labels={"x": "תאריך", "y": "שארית [']"}, title="שאריות")
            f.add_hline(0); f.update_layout(height=300); st.plotly_chart(f, width="stretch")
            st.caption("D(t) = פולינום(t) + Σ[a·cos(2πkt) + b·sin(2πkt)] – בהתאם לגישה בגיליון 'Mathematical Modelling'.")
    with sub[2]:
        mv = c_model_vs(daily, st_lat, st_lon, st_h)
        long = mv.melt(id_vars=["date"], value_vars=[c for c in mv if c.startswith("delta_")], var_name="model", value_name="delta")
        long["delta_arcmin"] = long["delta"] * 60
        f = px.scatter(long.dropna(), x="date", y="delta_arcmin", color="model", trendline="rolling", trendline_options=dict(window=8),
                       labels={"delta_arcmin": "מודל פחות מדוד [']"}, title="הפרש מודל-מדוד (בבר גיורא)")
        f.add_hrect(y0=-18, y1=18, fillcolor="gray", opacity=0.08, annotation_text="±18' (סטיית תקן מודל באזור)")
        f.update_layout(height=450); st.plotly_chart(f, width="stretch")
        yy = mv.groupby("year")[[c for c in mv if c.startswith("delta_")]].mean() * 60
        st.write("ממוצע שנתי של מודל פחות מדוד [דקות קשת]:")
        st.dataframe(yy.round(2), width="stretch")
        dl_buttons(mv, "model_vs_measured", "mvm")
    with sub[3]:
        c1, c2 = st.columns(2)
        a1 = c1.date_input("תקופה A", (dt.date(2024, 1, 1), dt.date(2024, 12, 31)), format="DD/MM/YYYY", key="pa")
        a2 = c2.date_input("תקופה B", (dt.date(2025, 1, 1), dt.date(2025, 12, 31)), format="DD/MM/YYYY", key="pb")
        if len(a1) == 2 and len(a2) == 2:
            pA = daily[daily["date"].between(pd.Timestamp(a1[0]), pd.Timestamp(a1[1]))]["D_dd"]
            pB = daily[daily["date"].between(pd.Timestamp(a2[0]), pd.Timestamp(a2[1]))]["D_dd"]
            if len(pA) > 1 and len(pB) > 1:
                from scipy import stats
                t, p = stats.ttest_ind(pB, pA, equal_var=False)
                dtc = ((pd.Timestamp(a2[0]) + (pd.Timestamp(a2[1]) - pd.Timestamp(a2[0])) / 2) - (pd.Timestamp(a1[0]) + (pd.Timestamp(a1[1]) - pd.Timestamp(a1[0])) / 2)).days / 365.25
                m = st.columns(4)
                m[0].metric("ממוצע A", f"{pA.mean():.4f}°", f"n={len(pA)}")
                m[1].metric("ממוצע B", f"{pB.mean():.4f}°", f"n={len(pB)}")
                m[2].metric("הפרש B-A", f"{(pB.mean()-pA.mean())*60:+.2f}'", f"{(pB.mean()-pA.mean())*60/dtc:+.2f}'/שנה" if dtc else "")
                m[3].metric("מובהקות (Welch t-test)", f"p={p:.3f}", "מובהק" if p < 0.05 else "לא מובהק", delta_color="off")
                f = go.Figure([go.Box(y=pA, name="A", boxpoints="all"), go.Box(y=pB, name="B", boxpoints="all")])
                f.update_layout(height=380); st.plotly_chart(f, width="stretch")
    with sub[4]:
        h = md.history
        if h.empty:
            st.info("גיליון D_bgy-1984-2019 לא נמצא.")
        else:
            f = go.Figure()
            f.add_scatter(x=h["year"], y=h["obs_observatory"], mode="lines+markers", name="מצפה BGY (היסטורי)")
            f.add_scatter(x=h["year"], y=h["obs_sukka"], mode="lines+markers", name="סוכה BGY (היסטורי)")
            f.add_scatter(x=h["year"], y=h["model_igrf"], mode="lines", name="IGRF (מהגיליון)", line=dict(dash="dot"))
            f.add_scatter(x=annual["year"] + 0.5, y=annual["D_mean"], mode="lines+markers", name="סוכה – ממוצעים מחושבים 2020+")
            ms = c_model_series(st_lat, st_lon, st_h, 1980, 2030, "IGRF", 0.5)
            f.add_scatter(x=ms["decimal_year"], y=ms["D"], mode="lines", name="IGRF-14 (חישוב מקומי)", line=dict(dash="dash"))
            f.update_layout(height=520, xaxis_title="שנה", yaxis_title="D [°]"); st.plotly_chart(f, width="stretch")
            allv["rate"] = allv["rate_prev_arcmin"]
            st.caption("קצב השינוי השנתי ירד מ-~4'-6'/שנה בשנות ה-80-2000 ל-~0'-2'/שנה בשנים האחרונות.")
            st.dataframe(allv.round(4), hide_index=True, width="stretch")

# ------------------------------------------------------------------------------- map
with tabs[5]:
    st.subheader("שכבת נקודות מדודות (QGIS)")
    c1, c2 = st.columns([2, 1])
    lay = c1.file_uploader("טען שכבה: GeoPackage / Shapefile (zip) / GeoJSON / KML / CSV", type=["gpkg", "zip", "geojson", "json", "kml", "csv"], key="layer_up")
    if lay is not None:
        try:
            gdf, layers = S.read_layer(lay.name, lay.getvalue())
            if len(layers) > 1:
                ln = c2.selectbox("Layer", layers)
                gdf, _ = S.read_layer(lay.name, lay.getvalue(), ln)
            ss.points_layer = pd.DataFrame(gdf.drop(columns="geometry"))
            ss.points_src = lay.name
        except Exception as ex:
            st.error(f"קריאת השכבה נכשלה: {ex}")
    if ss.get("points_layer") is None and not md.points.empty:
        ss.points_layer = S.points_from_meas(md.points); ss.points_src = "QGISDATA_2024_5 (מתוך MEAS)"
    P = ss.get("points_layer")
    if P is None or P.empty:
        st.info("אין שכבת נקודות. טען קובץ או ודא שגיליון QGISDATA קיים ב-MEAS.")
    else:
        P = P.reset_index(drop=True)
        if "name" not in P:
            P["name"] = P.index.astype(str)
        fields = S.numeric_fields(P)
        st.caption(f"מקור: {ss.points_src} – {len(P)} נקודות")
        c1, c2, c3 = st.columns(3)
        fld = c1.selectbox("שדה לצביעה", fields, index=fields.index("D_dd") if "D_dd" in fields else 0)
        mdl_date = c2.date_input("תאריך להשוואה למודל", dt.date(2024, 7, 1), format="DD/MM/YYYY", key="map_d")
        mdl = c3.selectbox("מודל", MODEL_KEYS, key="map_m")
        P["model_D"] = c_compute_D(tuple(P["lat"]), tuple(P["lon"]), mdl_date, mdl)
        if fld in P:
            P["resid_arcmin"] = (P[fld] - P["model_D"]) * 60
        fig = px.scatter_map(P, lat="lat", lon="lon", color=fld, hover_name="name",
                             hover_data={c: ":.4f" for c in [fld, "model_D"]} | {"itm_e": ":.0f", "itm_n": ":.0f"},
                             color_continuous_scale="Turbo", zoom=6.2, center=dict(lat=31.6, lon=35.0), height=650,
                             map_style="open-street-map")
        fig.add_scattermap(lat=[BGY["lat"]], lon=[BGY["lon"]], mode="markers+text", text=["BGY"],
                           marker=dict(size=16, color="black"), name="BGY")
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
        ev = st.plotly_chart(fig, width="stretch", on_select="rerun", selection_mode=("points", "box", "lasso"), key="map_sel")
        sel_idx = [p["point_index"] for p in (ev.selection.points if ev and ev.selection else []) if p.get("curve_number", 0) == 0]
        st.caption("לחץ על נקודה (Shift ללחיצה נוספת) או בחר בלאסו/מלבן. אפשר גם לבחור מהרשימה:")
        names = [f"{n} #{i}" for i, n in zip(P.index, P["name"])]
        pick = st.multiselect("נקודות נבחרות", names, default=[names[i] for i in sel_idx[:10]])
        idx = [names.index(p) for p in pick]
        if idx:
            st.dataframe(P.loc[idx].drop(columns=[c for c in ["geometry"] if c in P]).round(5), width="stretch", hide_index=True)
        st.divider()
        st.subheader("השוואה בין נקודות / מדידות")
        c1, c2, c3, c4 = st.columns(4)
        p1 = c1.selectbox("נקודה 1", names, index=idx[0] if idx else 0, key="cp1")
        f1 = c2.selectbox("מדידה/שדה בנקודה 1", fields, index=fields.index(fld), key="cf1")
        p2 = c3.selectbox("נקודה 2", names, index=idx[1] if len(idx) > 1 else min(1, len(names) - 1), key="cp2")
        f2_ = c4.selectbox("מדידה/שדה בנקודה 2", fields, index=fields.index(fld), key="cf2")
        r1 = P.loc[names.index(p1)].to_dict(); r2 = P.loc[names.index(p2)].to_dict()
        res = S.compare_points(r1, r2, f1, f2_, mdl, mdl_date)
        st.dataframe(pd.DataFrame([res]).T.rename(columns={0: "ערך"}).round(4), width="stretch")
        st.caption("נקודה זהה + שני שדות שונים = השוואה בין שתי מדידות באותה נקודה (למשל Dec12_2024 מול Dec12_2025).")
        if idx:
            st.subheader("חישוב מחדש לנקודות הנבחרות")
            c1, c2 = st.columns(2)
            ref_year = c1.selectbox("שנת ייחוס BGY", annual["year"].tolist()[::-1], key="ry_map")
            st.caption("אם בשכבה יש 'delta_from_bgy', הערך המעודכן = ממוצע BGY לשנה שנבחרה + הדלתא (ההנחה: הדלתא קבועה בזמן).")
            sel = P.loc[idx].copy()
            if "delta_from_bgy" in sel:
                bgy_y = float(annual.loc[annual["year"] == ref_year, "D_mean"].iloc[0])
                sel[f"D_{ref_year}"] = bgy_y + sel["delta_from_bgy"]
                sel["model_" + str(ref_year)] = E.compute(sel["lat"].values, sel["lon"].values, 0, ref_year + 0.5, mdl)["D"]
                sel["model_minus_reduced [']"] = (sel["model_" + str(ref_year)] - sel[f"D_{ref_year}"]) * 60
            st.dataframe(sel.round(4), width="stretch", hide_index=True)
            dl_buttons(sel, "selected_points", "selp")
        dl_buttons(P, "points_with_model", "allp")

# ------------------------------------------------------------------------------- kriging
with tabs[6]:
    st.subheader("רשת 'משוערכת' בקריגינג והשוואה למודל")
    P = ss.get("points_layer")
    if P is None or P.empty:
        st.info("נדרשת שכבת נקודות (לשונית מפה).")
    else:
        fields = S.numeric_fields(P)
        c1, c2, c3, c4 = st.columns(4)
        mode = c1.radio("משתנה לקריגינג", ["דלתא מ-BGY + ממוצע BGY לשנה", "ערך D מוחלט"], index=0 if "delta_from_bgy" in P else 1)
        kf = c2.selectbox("שדה", fields, index=fields.index("delta_from_bgy") if ("delta_from_bgy" in fields and mode.startswith("דלתא")) else (fields.index("D_dd") if "D_dd" in fields else 0))
        kyear = c3.selectbox("שנת יעד", annual["year"].tolist()[::-1], key="ky")
        vg = c4.selectbox("וריוגרמה", ["spherical", "exponential", "gaussian", "linear", "power"])
        c1, c2, c3, c4 = st.columns(4)
        latmin = c1.number_input("S lat", value=29.5, step=0.1); latmax = c2.number_input("N lat", value=33.4, step=0.1)
        lonmin = c3.number_input("W lon", value=34.2, step=0.1); lonmax = c4.number_input("E lon", value=35.9, step=0.1)
        c1, c2, c3 = st.columns(3)
        step = c1.number_input("צעד רשת [°]", value=0.05, step=0.01, format="%.3f")
        kmodel = c2.selectbox("מודל להשוואה", MODEL_KEYS, key="km")
        mask_dist = c3.number_input("מיסוך: מרחק מקסימלי מנקודה [ק\"מ] (0=ללא)", value=40.0, step=5.0)
        if st.button("הרץ קריגינג", type="primary"):
            glon = np.round(np.arange(lonmin, lonmax + 1e-9, step), 6); glat = np.round(np.arange(latmin, latmax + 1e-9, step), 6)
            v = P[kf].values.astype(float)
            with st.spinner("מחשב…"):
                Zk, Sk, OK = S.krige(P["lon"], P["lat"], v, glon, glat, variogram=vg)
                if mode.startswith("דלתא"):
                    Zk = Zk + float(annual.loc[annual["year"] == kyear, "D_mean"].iloc[0])
                Zm = c_model_grid(tuple(glon), tuple(glat), kyear + 0.5, kmodel, "D")
                if mask_dist > 0:
                    from scipy.spatial import cKDTree
                    px_, py_ = S.wgs_to_itm(P["lat"].values, P["lon"].values)
                    GL, GT = np.meshgrid(glon, glat); gx, gy = S.wgs_to_itm(GT.ravel(), GL.ravel())
                    dist, _ = cKDTree(np.c_[px_, py_]).query(np.c_[gx, gy])
                    m = (dist / 1000 > mask_dist).reshape(Zk.shape)
                    Zk = np.where(m, np.nan, Zk); Sk = np.where(m, np.nan, Sk)
                ss.krig = dict(glon=glon, glat=glat, Zk=Zk, Sk=Sk, Zm=Zm, year=kyear, model=kmodel, vg=vg,
                               params={k: float(v) for k, v in zip(["sill/scale", "range_km", "nugget"], np.round(OK.variogram_model_parameters, 6))},
                               field=kf, mode=mode)
        if "krig" in ss:
            K = ss.krig
            st.caption(f"פרמטרי וריוגרמה: {K['params']}")
            D = (K["Zm"] - K["Zk"]) * 60
            show = st.radio("תצוגה", ["קריגינג [°]", f"מודל {K['model']} [°]", "דלתא מודל-קריגינג [']", "אי-ודאות קריגינג (σ)"], horizontal=True)
            Z, cs = {"ק": (K["Zk"], "Turbo"), "מ": (K["Zm"], "Turbo"), "ד": (D, "RdBu_r"), "א": (K["Sk"] * (60 if K["mode"].startswith("ד") or True else 1), "Viridis")}[show[0]]
            f = go.Figure(go.Contour(x=K["glon"], y=K["glat"], z=Z, colorscale=cs, contours=dict(showlabels=True), zmid=0 if show[0] == "ד" else None,
                                     colorbar=dict(title="'" if show[0] in "דא" else "°")))
            f.add_scatter(x=P["lon"], y=P["lat"], mode="markers", marker=dict(size=5, color="black"), name="נקודות",
                          text=P["name"], hovertemplate="%{text}")
            f.add_scatter(x=[BGY["lon"]], y=[BGY["lat"]], mode="markers+text", text=["BGY"], marker=dict(size=12, symbol="star", color="white", line=dict(color="black", width=1)), name="BGY")
            f.update_layout(height=850, width=700, xaxis=dict(range=[K["glon"][0], K["glon"][-1]], constrain="domain"),
                            yaxis=dict(range=[K["glat"][0], K["glat"][-1]], scaleanchor="x", scaleratio=1 / np.cos(np.radians(31.5)), constrain="domain"),
                            title=f"{show} – {K['year']}")
            st.plotly_chart(f, width="stretch")
            m = st.columns(4)
            m[0].metric("דלתא ממוצעת", f"{np.nanmean(D):+.1f}'"); m[1].metric("ס\"ת דלתא", f"{np.nanstd(D):.1f}'")
            m[2].metric("מינימום", f"{np.nanmin(D):+.1f}'"); m[3].metric("מקסימום", f"{np.nanmax(D):+.1f}'")
            gdf = S.grid_to_frame(K["glon"], K["glat"], kriging_D=K["Zk"], kriging_sigma=K["Sk"], model_D=K["Zm"], delta_model_minus_krig_arcmin=D)
            if not md.grid.empty:
                with st.expander("השוואה לרשת GRID_KRIG הקיימת ב-MEAS"):
                    g = md.grid.copy()
                    g["new_kriging"] = S.sample_grid(K["glon"], K["glat"], K["Zk"], g["lon"], g["lat"])
                    for c in [c for c in g.columns if c.lower().startswith("dec")]:
                        g[f"diff_vs_{c} [']"] = (g["new_kriging"] - g[c]) * 60
                    st.dataframe(g.round(4), hide_index=True, width="stretch")
            c1, c2, c3 = st.columns(3)
            c1.download_button("⬇️ רשת Excel", X.to_excel({"grid": gdf, "params": pd.DataFrame([K["params"]])}), f"kriging_grid_{K['year']}.xlsx")
            c2.download_button("⬇️ רשת CSV (QGIS: Delimited text, X=lon Y=lat)", gdf.to_csv(index=False).encode(), f"kriging_grid_{K['year']}.csv")
            tif, ext = S.grid_to_geotiff(K["glon"], K["glat"], D if show[0] == "ד" else Z)
            c3.download_button(f"⬇️ Raster ({ext}) לתצוגה ב-QGIS", tif, f"grid_{K['year']}.{ext}")
            if st.checkbox("אימות צולב (Leave-one-out)"):
                with st.spinner("מריץ…"):
                    cv = S.krige_cross_validation(P["lon"], P["lat"], P[K["field"]].values, K["vg"])
                cv["loo_error_arcmin"] = cv["loo_error"] * 60
                st.metric("RMSE אימות צולב", f"{np.sqrt(np.nanmean(cv['loo_error_arcmin']**2)):.2f}'")
                st.plotly_chart(px.histogram(cv, x="loo_error_arcmin", nbins=40), width="stretch")

# ------------------------------------------------------------------------------- GEM
with tabs[7]:
    st.subheader("קבצי מגנטומטר GEM – בדיקת הפרעות")
    Hn = c_point(st_lat, st_lon, st_h, dt.date.today(), "WMMHR")["H"]
    c1, c2, c3 = st.columns(3)
    tol_nt = c1.number_input("סף מותר [nT]", value=10.0, step=1.0)
    c2.metric("שווה ערך בדקלינציה", f"{float(G.nT_to_arcmin(tol_nt, Hn)):.2f}'", f"H={Hn:,.0f} nT (WMMHR)", delta_color="off")
    minq = c3.number_input("איכות אות מינימלית (sq)", value=0, step=1)
    gf = st.file_uploader("קובץ GEM (txt / csv / xlsx), אפשר כמה", accept_multiple_files=True, key="gem_up")
    demo = st.checkbox("הצג קובץ לדוגמה (סינתטי)", value=not gf)
    files = [(f.name, f.getvalue()) for f in gf] if gf else []
    if demo:
        files += [("demo_ok.txt", G.sample_file(1).encode()), ("demo_disturbed.txt", G.sample_file(2, disturbed=True).encode())]
    rows = []
    for name, data in files:
        try:
            g = G.parse_gem(data, name)
            r = G.check_disturbance(g, tol_nt, Hn, minq or None)
        except Exception as ex:
            st.error(f"{name}: {ex}"); continue
        s = r["summary"]; rows.append(dict(file=name, **s))
        with st.expander(f"{name} – {s['status']}  (טווח {s['F_range']:.1f} nT ≈ {s['range_arcmin_equiv']:.2f}')", expanded=len(files) <= 2):
            d = r["data"]
            x = d["time"].astype(str) if "time" in d else d.index
            f = go.Figure()
            f.add_scatter(x=x, y=d["F_nT"], mode="lines+markers", name="F [nT]", marker=dict(size=4, color=np.where(d["flag"], "red", "#1f77b4")))
            f.add_hrect(y0=s["F_median"] - tol_nt / 2, y1=s["F_median"] + tol_nt / 2, fillcolor="green", opacity=0.1, annotation_text=f"±{tol_nt/2:.0f} nT")
            f.update_layout(height=320, yaxis_title="F [nT]"); st.plotly_chart(f, width="stretch")
            mF = c_point(st_lat, st_lon, st_h, dt.date.today(), "WMMHR")["F"]
            st.caption(f"F חציוני {s['F_median']:.1f} nT | מודל WMMHR בתחנה {mF:.1f} nT (הפרש {s['F_median']-mF:+.1f} nT – אנומליה מקומית/כיול) | קפיצה מקסימלית {s['max_jump']:.1f} nT")
    if rows:
        summ = pd.DataFrame(rows); st.dataframe(summ.round(2), hide_index=True, width="stretch")
        dl_buttons(summ, "gem_summary", "gem")
    st.caption("הקשר: ΔD ≈ ΔY/H [רדיאנים]. ב-BGY ‏H≈30,170 nT ולכן 10 nT ≈ 1.1'. הפורמט המדויק של קובץ ה-GEM ייבדק מול קובץ אמיתי לאחר הרכש.")

# ------------------------------------------------------------------------------- NOAA calculators
with tabs[8]:
    st.subheader("מחשבוני שדה מגנטי – חישוב מקומי (ללא חיבור ל-NOAA)")
    st.caption("מקדמי WMM-2025, WMMHR-2025 ו-IGRF-14 הרשמיים מחושבים מקומית. התוצאות נבדקו מול הקוד הרשמי של NOAA (הפרש < 0.001 nT).")
    ct = st.tabs(["Declination", "Historic Declination", "Magnetic Field", "Component Grid", "Correct My Compass", "Lat/Lon ↔ ITM"])
    # --- 1 declination
    with ct[0]:
        lat, lon, h, ref = latlon_input("c1")
        d0 = date_input("תאריך", "c1d")
        mdl = model_select("c1m", date_year=E.decimal_year(d0))
        r = c_point(lat, lon, h, d0, mdl, ref)
        sv = r["dD"]
        st.success(f"### Declination = {E.fmt_dm(r['D'])} ± {E.fmt_dm(r['uD'])[:-2]}  changing by {abs(sv):.1f}' {'E' if sv >= 0 else 'W'} per year")
        c = st.columns(4)
        c[0].metric("D [°]", f"{r['D']:.4f}"); c[1].metric("D [° ' \"]", E.fmt_dms(r["D"])); c[2].metric("שינוי שנתי", f"{sv:+.2f}'/yr"); c[3].metric("אי-ודאות", f"±{r['uD']:.2f}°")
        if not annual.empty and abs(lat - BGY["lat"]) < 1.5:
            yr = int(d0.year) if d0.year in annual["year"].values else int(annual["year"].max())
            pb = E.point(BGY["lat"], BGY["lon"], BGY["h_km"], yr + 0.5, mdl if E.MODEL_INFO[mdl]["start"] <= yr + 0.5 <= E.MODEL_INFO[mdl]["end"] else "IGRF")
            off = pb["D"] - float(annual.loc[annual["year"] == yr, "D_mean"].iloc[0])
            st.info(f"תיקון אמפירי לפי BGY ({yr}): המודל גבוה ב-{off*60:+.1f}' מהמדוד ⇒ דקלינציה מתוקנת ≈ **{r['D']-off:.4f}° ({E.fmt_dm(r['D']-off)})**")
        tbl = pd.DataFrame([dict(Date=d0, Model=mdl, Latitude=lat, Longitude=lon, Elevation_km=h, Declination=r["D"], SV_arcmin_yr=sv, Uncertainty_deg=r["uD"])])
        dl_buttons(tbl, "declination", "c1dl")
    # --- 2 historic
    with ct[1]:
        lat, lon, h, ref = latlon_input("c2")
        c1, c2 = st.columns(2)
        y0 = c1.number_input("שנת התחלה", 1900, 2030, 1950); y1 = c2.number_input("שנת סיום", 1900, 2030, 2026)
        yrs = np.arange(int(y0), int(y1) + 1, dtype=float)
        ser = E.time_series(lat, lon, h, yrs, "IGRF", ref)
        ser2 = E.time_series(lat, lon, h, yrs + 0.5, "IGRF", ref)
        hd = pd.DataFrame(dict(Date=yrs.astype(int), Declination=ser["D"], DM=[E.fmt_dm(v) for v in ser["D"]],
                               Change_arcmin_yr=(ser2["D"].values - ser["D"].values) * 120, Model="IGRF-14"))
        f = go.Figure(); f.add_scatter(x=hd["Date"], y=hd["Declination"], mode="lines+markers", name="IGRF-14")
        if abs(lat - BGY["lat"]) < 0.3 and abs(lon - BGY["lon"]) < 0.3:
            if not md.history.empty:
                f.add_scatter(x=md.history["year"], y=md.history["obs_observatory"], mode="markers", name="נמדד – מצפה BGY")
            f.add_scatter(x=annual["year"] + 0.5, y=annual["D_mean"], mode="markers", name="נמדד – סוכה BGY")
        f.update_layout(height=420, xaxis_title="שנה", yaxis_title="D [°]"); st.plotly_chart(f, width="stretch")
        st.dataframe(hd.round(4), hide_index=True, width="stretch")
        st.caption("במקור NOAA המחשבון הזה מוגבל לארה\"ב (פולינום USD עד 1984). כאן הוא מחושב לכל מקום לפי IGRF-14 (1900-2030). "
                   "למודל gufm1 (1590-1900) אין כרגע קובץ מקדמים – אפשר להוסיף בהמשך.")
        dl_buttons(hd, "historic_declination", "c2dl")
    # --- 3 magnetic field
    with ct[2]:
        lat, lon, h, ref = latlon_input("c3", with_alt=True)
        c1, c2, c3 = st.columns(3)
        ds = c1.date_input("Start", dt.date.today(), format="DD/MM/YYYY", key="c3s"); de = c2.date_input("End", dt.date.today(), format="DD/MM/YYYY", key="c3e")
        stp = c3.number_input("Step size [years]", value=1.0, min_value=0.01, step=0.25)
        mdl = model_select("c3m", date_year=E.decimal_year(ds))
        t0, t1 = E.decimal_year(ds), E.decimal_year(de)
        tl = np.arange(t0, t1 + 1e-9, stp) if t1 >= t0 else np.array([t0])
        if len(tl) > 5000:
            st.error("יותר מדי צעדים"); st.stop()
        ser = E.time_series(lat, lon, h, tl, mdl, ref)
        fd = pd.DataFrame({"Date": ser["decimal_year"].round(4), "Declination (+E/-W) [°]": ser["D"], "Inclination (+D/-U) [°]": ser["I"],
                           "Horizontal Intensity [nT]": ser["H"], "North Comp (+N/-S) [nT]": ser["X"], "East Comp (+E/-W) [nT]": ser["Y"],
                           "Vertical Comp (+D/-U) [nT]": ser["Z"], "Total Field [nT]": ser["F"]})
        st.dataframe(fd.round(3).style.format(precision=3), hide_index=True, width="stretch")
        p = c_point(lat, lon, h, t0, mdl, ref)
        sv = pd.DataFrame([{"": "Change/year", "Declination": f"{p['dD']:+.2f}'/yr", "Inclination": f"{p['dI']:+.2f}'/yr", "Horizontal": f"{p['dH']:+.1f} nT/yr",
                            "North": f"{p['dX']:+.1f} nT/yr", "East": f"{p['dY']:+.1f} nT/yr", "Vertical": f"{p['dZ']:+.1f} nT/yr", "Total": f"{p['dF']:+.1f} nT/yr"},
                           {"": "Uncertainty", "Declination": f"±{p['uD']:.2f}°", "Inclination": f"±{p['uI']:.2f}°", "Horizontal": f"±{p['uH']:.0f} nT",
                            "North": f"±{p['uX']:.0f} nT", "East": f"±{p['uY']:.0f} nT", "Vertical": f"±{p['uZ']:.0f} nT", "Total": f"±{p['uF']:.0f} nT"}])
        st.dataframe(sv, hide_index=True, width="stretch")
        if len(fd) > 2:
            comp = st.selectbox("גרף רכיב", fd.columns[1:])
            st.plotly_chart(px.line(fd, x="Date", y=comp, markers=True), width="stretch")
        dl_buttons(fd, "magnetic_field", "c3dl")
    # --- 4 component grid
    with ct[3]:
        c1, c2, c3 = st.columns(3)
        s_lat = c1.number_input("Southern most lat", value=29.5, step=0.5); n_lat = c2.number_input("Northern most lat", value=33.5, step=0.5)
        lat_st = c3.number_input("Lat step", value=0.25, min_value=0.01, step=0.05)
        c1, c2, c3 = st.columns(3)
        w_lon = c1.number_input("Western most long", value=34.0, step=0.5); e_lon = c2.number_input("Eastern most long", value=36.0, step=0.5)
        lon_st = c3.number_input("Lon step", value=0.25, min_value=0.01, step=0.05)
        c1, c2, c3 = st.columns(3)
        elev = c1.number_input("Elevation [km]", value=0.0)
        comp = c2.selectbox("Magnetic component", ["D", "I", "F", "H", "X", "Y", "Z", "dD", "dI", "dF", "dH", "dX", "dY", "dZ"],
                            format_func=lambda k: {"D": "Declination", "I": "Inclination", "F": "Total field", "H": "Horizontal", "X": "North", "Y": "East", "Z": "Vertical"}.get(k, k + " (SV)"))
        gd = c3.date_input("Date", dt.date.today(), format="DD/MM/YYYY", key="c4d")
        mdl = model_select("c4m", date_year=E.decimal_year(gd))
        glat = np.arange(s_lat, n_lat + 1e-9, lat_st); glon = np.arange(w_lon, e_lon + 1e-9, lon_st)
        if glat.size * glon.size > 40000:
            st.error("רשת גדולה מדי (מעל 40,000 צמתים)")
        else:
            if mdl == "WMMHR" and glat.size * glon.size > 3000:
                st.caption("WMMHR ברשת גדולה לוקח מספר שניות…")
            Zg = c_model_grid(tuple(glon), tuple(glat), gd, mdl, comp, elev)
            f = go.Figure(go.Contour(x=glon, y=glat, z=Zg, colorscale="Turbo", contours=dict(showlabels=True)))
            f.update_layout(height=650, title=f"{comp} – {mdl} – {gd}", yaxis=dict(scaleanchor="x", scaleratio=1 / np.cos(np.radians(np.mean(glat)))))
            st.plotly_chart(f, width="stretch")
            gdf = S.grid_to_frame(glon, glat, **{comp: Zg}); gdf.insert(0, "Date", E.decimal_year(gd))
            st.dataframe(gdf.round(5), hide_index=True, width="stretch", height=300)
            dl_buttons(gdf, f"grid_{comp}_{mdl}", "c4dl")
    # --- 5 compass
    with ct[4]:
        c1, c2 = st.columns([3, 1])
        b = c1.number_input("Compass bearing [°]", value=0.0, min_value=0.0, max_value=360.0, step=1.0)
        lat, lon, h, ref = latlon_input("c5")
        d5 = date_input("תאריך", "c5d")
        mdl = model_select("c5m", date_year=E.decimal_year(d5))
        r = c_point(lat, lon, h, d5, mdl, ref)
        true_b = (b + r["D"]) % 360
        st.success(f"### True bearing = {true_b:.2f}°  ({E.fmt_dms(true_b, 0)})")
        st.write(f"Declination = {r['D']:.3f}° ({E.fmt_dm(r['D'])}), ±{r['uD']:.2f}°.  נוסחה: אזימוט אמיתי = אזימוט מצפן + דקלינציה (מזרח חיובי).")
        if not annual.empty:
            yr = int(annual["year"].max())
            emp = float(annual.loc[annual["year"] == yr, "D_mean"].iloc[0])
            st.info(f"עם דקלינציה נמדדת של BGY ({yr}: {emp:.4f}°): אזימוט אמיתי = **{(b+emp)%360:.2f}°**")
        st.caption("להמרה מאזימוט אמיתי לגריד ITM יש להוסיף גם את התכנסות המרידיאנים (Grid convergence) – מוצג בלשונית הבאה.")
    # --- 6 coordinates
    with ct[5]:
        c1, c2 = st.columns(2)
        with c1:
            st.write("**WGS84 → ITM**")
            la = st.number_input("Lat", value=BGY["lat"], format="%.6f", key="cv_la"); lo = st.number_input("Lon", value=BGY["lon"], format="%.6f", key="cv_lo")
            e, n = S.wgs_to_itm(la, lo); st.code(f"E = {float(e):.2f}\nN = {float(n):.2f}")
        with c2:
            st.write("**ITM → WGS84**")
            e2 = st.number_input("E", value=float(BGY["itm_e"]), key="cv_e"); n2 = st.number_input("N", value=float(BGY["itm_n"]), key="cv_n")
            la2, lo2 = S.itm_to_wgs(e2, n2); st.code(f"Lat = {float(la2):.7f}  ({E.fmt_dms(float(la2))})\nLon = {float(lo2):.7f}  ({E.fmt_dms(float(lo2))})")
        from pyproj import Proj
        conv = -Proj("EPSG:2039").get_factors(lo, la).meridian_convergence
        st.write(f"התכנסות מרידיאנים (ITM) בנקודה: **{conv:+.4f}°** → אזימוט גריד = אזימוט אמיתי − ({conv:+.4f}°). "
                 f"זווית צפון מגנטי מול צפון גריד ≈ D − γ.")

# ------------------------------------------------------------------------------- database
with tabs[9]:
    st.subheader("מסד הנתונים PostgreSQL (השרת geophyse1)")
    url = CFG.db_url()
    if not url:
        st.warning("לא הוגדר חיבור (config.ini). ראה db/SETUP_geophyse1.md או הרץ setup_server.bat.")
    else:
        from sqlalchemy.engine import make_url
        u = make_url(url)
        st.caption(f"שרת: {u.host}:{u.port} | מסד: {u.database} | משתמש: {u.username}")
        try:
            eng = get_engine()
            stt = DB.db_status(eng)
            c = st.columns(4)
            c[0].metric("קריאות במסד", stt.get("readings", 0)); c[1].metric("קבצים גולמיים", stt.get("raw_files", 0))
            c[2].metric("נקודות שטח", stt.get("points", 0))
            li = stt.get("last_import")
            c[3].metric("ייבוא אחרון", dt.datetime.fromtimestamp(li).strftime("%d/%m/%Y %H:%M") if li else "-")
        except Exception as ex:
            st.error(f"אין חיבור: {ex}")
            eng = None
        if eng is not None:
            st.divider()
            st.write("**ייבוא קובץ MEAS שלם למסד** (הגירה ראשונית, או קובץ MEAS ישן/נוסף). ייבוא חוזר בטוח – כפילויות מדולגות.")
            mf_ = st.file_uploader("MEAS.xlsx", type=["xlsx", "xlsm"], key="db_meas_up")
            cc = st.columns(3)
            if cc[0].button("ייבא למסד", type="primary", disabled=mf_ is None and not DEFAULT_MEAS):
                data_, name_ = (mf_.getvalue(), mf_.name) if mf_ else (open(DEFAULT_MEAS, "rb").read(), os.path.basename(DEFAULT_MEAS))
                with st.spinner("מייבא…"):
                    res = DB.import_meas_workbook(eng, _load_bytes(data_, name_), name_)
                st.success(f"{name_}: {res['readings']} קריאות חדשות, {res['history']} שורות היסטוריות, {res['points']} נקודות, "
                           f"{res['grids']} רשתות GRID_KRIG, {res['settings']} הגדרות")
                if ss.db_mode:
                    reload_db()
            if cc[1].button("יצירת/עדכון טבלאות"):
                try:
                    DB.init_schema(eng); st.success("הסכמה geomag מעודכנת")
                except Exception as ex:
                    st.error(ex)
            if cc[2].button("שמירת רשת הקריגינג האחרונה", disabled="krig" not in ss):
                K = ss.krig
                gdf = S.grid_to_frame(K["glon"], K["glat"], value=K["Zk"], sigma=K["Sk"])
                rid = DB.save_grid(eng, gdf.dropna(), "value", K["year"] + 0.5, "kriging", K["model"], K["vg"], K["params"], "sigma")
                st.success(f"נשמר run_id={rid} (שכבה ב-QGIS: geomag.grid_node)")
            st.divider()
            st.write("**ייצוא המסד לקובץ Excel בפורמט MEAS** (גיליון לכל שנה כמו AVGyyyy, ממוצעים שנתיים, היסטוריה, נקודות)")
            if st.button("הכן קובץ"):
                vm = pd.read_sql("SELECT * FROM geomag.v_meas", eng)
                sheets = {f"AVG{y}": g.drop(columns=["year", "station"]) for y, g in vm.groupby("year")}
                sheets = {"ANNUAL": annual, **sheets, "HISTORY_1984_2019": md.history, "POINTS": md.points}
                ss.db_export = X.to_excel(sheets)
            if "db_export" in ss:
                st.download_button("⬇️ MEAS_from_DB.xlsx", ss.db_export, f"MEAS_from_DB_{dt.date.today():%Y%m%d}.xlsx")

# ------------------------------------------------------------------------------- help
with tabs[10]:
    st.markdown(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "HELP_he.md"), encoding="utf-8").read())
