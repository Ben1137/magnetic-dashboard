"""Excel / PNG / annual-report export."""
from __future__ import annotations

import base64
import datetime as dt
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from geomag import engine as E


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for c in d.columns:
        if isinstance(d[c].dtype, pd.DatetimeTZDtype):
            d[c] = d[c].dt.tz_localize(None)
        if d[c].dtype == object:
            d[c] = d[c].apply(lambda v: v if not isinstance(v, (list, dict, np.ndarray)) else str(v))
    if "geometry" in d:
        d = d.drop(columns="geometry")
    return d


def to_excel(sheets: dict[str, pd.DataFrame], rtl=True, charts: dict | None = None) -> bytes:
    """sheets: {name: df}. charts: {sheet_name: (x_col, [y_cols], title)} adds a native Excel line chart."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter", datetime_format="yyyy-mm-dd hh:mm", date_format="yyyy-mm-dd") as xw:
        wb = xw.book
        hdr = wb.add_format({"bold": True, "bg_color": "#1F4E79", "font_color": "white", "border": 1, "text_wrap": True})
        for name, df in sheets.items():
            if df is None or len(df) == 0:
                continue
            sname = str(name)[:31]
            d = _clean(df)
            d.to_excel(xw, sheet_name=sname, index=False)
            ws = xw.sheets[sname]
            if rtl:
                ws.right_to_left()
            for i, c in enumerate(d.columns):
                ws.write(0, i, str(c), hdr)
                width = min(max(len(str(c)), *(len(str(v)) for v in d[c].head(50))) + 2, 40)
                ws.set_column(i, i, width)
            ws.freeze_panes(1, 0)
            ws.autofilter(0, 0, len(d), len(d.columns) - 1)
            if charts and name in charts:
                xcol, ycols, title = charts[name]
                ch = wb.add_chart({"type": "scatter", "subtype": "straight_with_markers"})
                xi = list(d.columns).index(xcol)
                for yc in ycols:
                    yi = list(d.columns).index(yc)
                    ch.add_series({"name": yc, "categories": [sname, 1, xi, len(d), xi],
                                   "values": [sname, 1, yi, len(d), yi], "marker": {"type": "circle", "size": 4}})
                ch.set_title({"name": title}); ch.set_size({"width": 900, "height": 420})
                ws.insert_chart(1, len(d.columns) + 1, ch)
    return buf.getvalue()


def avg_sheet_rows(obs: pd.DataFrame) -> pd.DataFrame:
    """New observations in the same column order Amos uses in AVG2026 (for copy/paste into MEAS):
    FILE | DATE | JULIAN DAY | D | M | S | DD | Observer | Note"""
    d = obs.sort_values("datetime")
    return pd.DataFrame({
        "FILE": d["file_id"], "DATE": d["date"].dt.date, "JULIAN DAY": d["date"].dt.dayofyear,
        "D": d["D_d"], "M": d["D_m"], "S": d["D_s"], "DD": d["D_dd"].round(6),
        "Observer": d["observer"], "Note": d["note"], "Time": d["datetime"].dt.strftime("%H:%M"),
    })


# ----------------------------------------------------------------------------- figures (PNG, English labels)
def fig_timeseries(daily: pd.DataFrame, annual: pd.DataFrame, trend=None, model_df=None, title="BGY declination"):
    fig, ax = plt.subplots(figsize=(11, 4.8), dpi=130)
    ax.plot(daily["date"], daily["D_dd"], "o", ms=3.5, color="#1f77b4", alpha=.75, label="Daily mean (measured)")
    if annual is not None and not annual.empty:
        for _, r in annual.iterrows():
            ax.hlines(r["D_mean"], pd.Timestamp(int(r["year"]), 1, 1), pd.Timestamp(int(r["year"]), 12, 31),
                      color="#d62728", lw=2.2)
        ax.plot([], [], color="#d62728", lw=2.2, label="Annual mean")
    if trend is not None:
        tt = np.linspace(daily["decimal_year"].min(), daily["decimal_year"].max(), 600)
        dates = [pd.Timestamp(int(t), 1, 1) + pd.Timedelta(days=(t % 1) * 365.25) for t in tt]
        ax.plot(dates, trend["predict"](tt), color="#2ca02c", lw=1.4, label="Trend + seasonal fit")
    if model_df is not None:
        for c, col in (("model_WMMHR", "#9467bd"), ("model_IGRF", "#8c564b")):
            if c in model_df and model_df[c].notna().any():
                ax.plot(model_df["date"], model_df[c], "-", color=col, lw=1, label=c.replace("model_", "Model "))
    ax.set_ylabel("Declination [deg E]"); ax.set_title(title)
    ax.grid(alpha=.3); ax.legend(fontsize=8, loc="best")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    sec = ax.secondary_yaxis("right", functions=(lambda x: (x - np.floor(x)) * 60, lambda m: m / 60))
    sec.set_ylabel("arc-min (fraction of degree)")
    fig.tight_layout()
    return fig


def fig_annual(annual_all: pd.DataFrame):
    fig, ax1 = plt.subplots(figsize=(11, 4.2), dpi=130)
    ax1.plot(annual_all["year"], annual_all["D_mean"], "o-", color="#d62728", label="Annual mean D")
    ax1.set_ylabel("Declination [deg]"); ax1.grid(alpha=.3)
    ax2 = ax1.twinx()
    ax2.bar(annual_all["year"], annual_all["rate_prev_arcmin"], alpha=.3, color="#1f77b4", label="Annual change")
    ax2.set_ylabel("Annual change [arc-min/yr]")
    ax1.set_title("BGY annual declination and secular change")
    fig.tight_layout()
    return fig


def fig_png(fig) -> bytes:
    buf = io.BytesIO(); fig.savefig(buf, format="png", bbox_inches="tight"); plt.close(fig)
    return buf.getvalue()


def _img(b: bytes) -> str:
    return f'<img src="data:image/png;base64,{base64.b64encode(b).decode()}" style="width:100%;max-width:1000px">'


def annual_report_html(year: int, annual: pd.DataFrame, daily: pd.DataFrame, figs: list[bytes],
                       model_rows: list[dict], flagged: pd.DataFrame, notes: str = "", station="BGY - בר גיורא") -> str:
    r = annual[annual["year"] == year].iloc[0]
    prev = annual[annual["year"] == year - 1]
    rate = r["rate_prev_arcmin"]
    epoch_next = year + 1
    tbl = annual[["year", "D_mean", "D_dms", "n_days", "n_readings", "D_std", "rate_prev_arcmin", "rate_fit_arcmin"]].copy()
    tbl.columns = ["שנה", "D ממוצע [°]", "D [° ' \"]", "ימי מדידה", "קריאות", "ס\"ת [°]", "שינוי שנתי [']", "שיפוע תוך-שנתי [']"]
    tbl_html = tbl.round(4).to_html(index=False, border=0, classes="t")
    mrows = "".join(f"<tr><td>{m['model']}</td><td>{m['D']:.4f}</td><td>{E.fmt_dm(m['D'])}</td><td>{m['delta']*60:+.1f}'</td><td>±{m['uD']*60:.0f}'</td></tr>" for m in model_rows)
    fl = flagged[["date", "D_dd", "flag_reason"]].copy() if flagged is not None and not flagged.empty else pd.DataFrame()
    fl_html = fl.to_html(index=False, border=0, classes="t") if not fl.empty else "<p>לא נפסלו מדידות.</p>"
    return f"""<!DOCTYPE html><html dir="rtl" lang="he"><head><meta charset="utf-8">
<title>דוח דקלינציה מגנטית שנתי {year}</title>
<style>body{{font-family:Arial,David,sans-serif;max-width:1050px;margin:auto;padding:24px;color:#222}}
h1{{color:#1F4E79;border-bottom:3px solid #1F4E79}} h2{{color:#1F4E79;margin-top:28px}}
.kpi{{display:flex;gap:16px;flex-wrap:wrap}} .k{{border:1px solid #ccd;border-radius:8px;padding:12px 18px;min-width:180px}}
.k b{{display:block;font-size:22px;color:#1F4E79}} table.t{{border-collapse:collapse;width:100%;font-size:13px}}
table.t td,table.t th{{border:1px solid #ccd;padding:4px 6px;text-align:center}} table.t th{{background:#1F4E79;color:#fff}}
.small{{font-size:12px;color:#555}} @media print{{.noprint{{display:none}}}}</style></head><body>
<h1>המרכז למיפוי ישראל – דוח דקלינציה מגנטית לשנת {year}</h1>
<p class="small">תחנה: {station} | הופק: {dt.date.today():%d/%m/%Y} | מקור: מדידות שבועיות/חודשיות בסוכה המגנטית</p>
<h2>1. המוצר השנתי</h2>
<div class="kpi">
<div class="k">דקלינציה ממוצעת {year}<b>{r['D_mean']:.4f}° E</b>{r['D_dms']}</div>
<div class="k">קצב שינוי שנתי (מול {year-1})<b>{rate:+.1f}' לשנה</b>{'' if prev.empty else f"{prev.iloc[0]['D_mean']:.4f}° ב-{year-1}"}</div>
<div class="k">ימי מדידה / קריאות<b>{int(r['n_days'])} / {int(r['n_readings'])}</b>ס"ת {r['D_std']*60:.1f}'</div>
<div class="k">ערך מוצע לפרסום לתחילת {epoch_next}<b>{E.fmt_dm(r['D_mean'])}</b>שינוי {rate:+.1f}'/שנה</div>
</div>
<h2>2. השוואה למודלים העולמיים (באמצע השנה)</h2>
<table class="t"><tr><th>מודל</th><th>D [°]</th><th>D</th><th>מודל פחות מדוד</th><th>אי-ודאות מודל (1σ)</th></tr>{mrows}</table>
<h2>3. גרפים</h2>{''.join(_img(f) for f in figs)}
<h2>4. סדרה רב-שנתית</h2>{tbl_html}
<h2>5. מדידות שנפסלו / סומנו (ניפוי רעשים)</h2>{fl_html}
<h2>6. הערות</h2><p>{notes or '—'}</p>
<p class="small">הממוצע השנתי = ממוצע הממוצעים היומיים לאחר ניפוי. קצב השינוי = הפרש ממוצעים שנתיים עוקבים. ערכי המודל חושבו מקומית ממקדמי WMM-2025 / WMMHR-2025 / IGRF-14 הרשמיים (NOAA/IAGA).</p>
<p class="noprint small">להפקת PDF: Ctrl+P ← Save as PDF.</p>
</body></html>"""
