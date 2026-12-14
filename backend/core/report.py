"""Printable annual declination report (HTML, Hebrew or English). Print to PDF from the browser."""
from __future__ import annotations

import datetime as dt
import html

import pandas as pd

from core import export as X
from geomag import engine as E

TXT = {
    "he": dict(
        title="דוח דקלינציה מגנטית לשנת {y}", org="המרכז למיפוי ישראל",
        meta="תחנה: {st} | הופק: {d} | מקור: מדידות בסוכה המגנטית, מסד הנתונים geomag",
        s1="1. המוצר השנתי", s2="2. השוואה למודלים העולמיים (אמצע השנה)", s3="3. גרפים", s4="4. סדרה רב-שנתית",
        s5="5. מדידות שנפסלו או סומנו", s6="6. הערות", s7="7. שיטה ובקרת איכות",
        k_mean="דקלינציה ממוצעת {y}", k_rate="קצב שינוי שנתי (מול {p})", k_days="ימי מדידה / קריאות", k_pub="ערך מוצע לפרסום לתחילת {n}",
        per_year="לשנה", std="ס\"ת", in_prev="ב-{p}",
        m_cols=["מודל", "D [°]", "D", "מודל פחות נמדד", "אי־ודאות מודל (1σ)"],
        a_cols=["שנה", "D ממוצע [°]", "D [° ' \"]", "ימי מדידה", "קריאות", "ס\"ת [']", "שינוי שנתי [']", "שיפוע תוך־שנתי [']"],
        f_cols=["תאריך", "D [°]", "סיבה"], none_flagged="לא נפסלו מדידות.",
        method=("הממוצע השנתי = ממוצע הממוצעים היומיים, אחרי סינון חריגים. קצב השינוי = הפרש בין ממוצעים שנתיים עוקבים. "
                "סינון: {qc}. ערכי המודלים חושבו מקומית ממקדמי WMM-2025, WMMHR-2025 ו-IGRF-14 הרשמיים."),
        print_hint="להפקת PDF: Ctrl+P ← שמירה כ-PDF.", published="פורסם", draft="טיוטה (לא פורסם)",
    ),
    "en": dict(
        title="Magnetic declination annual report {y}", org="Survey of Israel",
        meta="Station: {st} | Generated: {d} | Source: magnetic hut measurements, geomag database",
        s1="1. Annual product", s2="2. Comparison with global models (mid-year)", s3="3. Charts", s4="4. Multi-year series",
        s5="5. Rejected or flagged readings", s6="6. Notes", s7="7. Method and quality control",
        k_mean="Mean declination {y}", k_rate="Annual change (vs {p})", k_days="Days / readings", k_pub="Proposed value for 1 Jan {n}",
        per_year="per year", std="std", in_prev="in {p}",
        m_cols=["Model", "D [°]", "D", "Model − measured", "Model uncertainty (1σ)"],
        a_cols=["Year", "Mean D [°]", "D [° ' \"]", "Days", "Readings", "Std [']", "Annual change [']", "In-year slope [']"],
        f_cols=["Date", "D [°]", "Reason"], none_flagged="No readings were rejected.",
        method=("Annual mean = mean of the daily means after outlier filtering. Annual change = difference of consecutive annual means. "
                "Filter: {qc}. Model values computed locally from the official WMM-2025, WMMHR-2025 and IGRF-14 coefficients."),
        print_hint="To make a PDF: Ctrl+P → Save as PDF.", published="Published", draft="Draft (not published)",
    ),
}


def _table(df: pd.DataFrame, cols: list[str]) -> str:
    d = df.copy()
    d.columns = cols
    return d.to_html(index=False, border=0, classes="t", na_rep="—", escape=True)


def build(year: int, lang: str, annual: pd.DataFrame, daily: pd.DataFrame, obs: pd.DataFrame, history_all: pd.DataFrame,
          model_rows: list[dict], qc_text: str, notes: str = "", station="BGY – Bar Giora / בר גיורא",
          published: dict | None = None) -> str:
    T = TXT["he" if lang == "he" else "en"]
    r = annual[annual["year"] == year].iloc[0]
    prev = annual[annual["year"] == year - 1]
    rate = r["rate_prev_arcmin"]
    rate_s = "—" if pd.isna(rate) else f"{rate:+.1f}'"

    dsel = daily[daily["year"].between(year - 4, year)]
    asel = annual[annual["year"].between(year - 4, year)]
    from core import analysis as A
    trend = A.fit_trend(dsel, 1, 1)
    figs = [X.fig_png(X.fig_timeseries(dsel, asel, trend, None, f"BGY declination {year - 4}-{year}")),
            X.fig_png(X.fig_annual(history_all))]

    mrows = "".join(
        f"<tr><td>{m['model']}</td><td>{m['D']:.4f}</td><td>{E.fmt_dm(m['D'])}</td><td>{m['delta'] * 60:+.1f}'</td><td>±{m['uD'] * 60:.0f}'</td></tr>"
        for m in model_rows)
    tbl = annual[["year", "D_mean", "D_dms", "n_days", "n_readings", "D_std", "rate_prev_arcmin", "rate_fit_arcmin"]].copy()
    tbl["D_mean"] = tbl["D_mean"].round(4)
    tbl["D_std"] = (tbl["D_std"] * 60).round(2)
    tbl["rate_prev_arcmin"] = tbl["rate_prev_arcmin"].round(2)
    tbl["rate_fit_arcmin"] = tbl["rate_fit_arcmin"].round(2)
    fl = obs[(~obs["use"]) & (obs["year"] == year)]
    reason_col = "flag_reason" if lang == "he" else "flag_reason_en"
    fl_html = (_table(pd.DataFrame({"d": fl["datetime"].dt.strftime("%d/%m/%Y %H:%M"), "v": fl["D_dd"].round(5), "r": fl[reason_col]}), T["f_cols"])
               if not fl.empty else f"<p>{T['none_flagged']}</p>")
    pub = (f"<span class='tag ok'>{T['published']} {published['published_on']} · {html.escape(published.get('approved_by') or '')}</span>"
           if published and published.get("published") else f"<span class='tag'>{T['draft']}</span>")
    d = "rtl" if lang == "he" else "ltr"
    imgs = "".join(X._img(f) for f in figs)
    return f"""<!DOCTYPE html><html dir="{d}" lang="{lang}"><head><meta charset="utf-8">
<title>{T['title'].format(y=year)}</title>
<style>body{{font-family:'Segoe UI',Arial,David,sans-serif;max-width:1050px;margin:auto;padding:24px;color:#222}}
h1{{color:#1F4E79;border-bottom:3px solid #1F4E79;padding-bottom:6px}} h2{{color:#1F4E79;margin-top:28px}}
.kpi{{display:flex;gap:16px;flex-wrap:wrap}} .k{{border:1px solid #ccd;border-radius:8px;padding:12px 18px;min-width:200px}}
.k b{{display:block;font-size:22px;color:#1F4E79;direction:ltr;unicode-bidi:isolate}} table.t{{border-collapse:collapse;width:100%;font-size:13px}}
table.t td,table.t th{{border:1px solid #ccd;padding:4px 6px;text-align:center}} table.t td{{unicode-bidi:plaintext}} .n{{direction:ltr;unicode-bidi:isolate}} table.t th{{background:#1F4E79;color:#fff}}
.small{{font-size:12px;color:#555}} .tag{{display:inline-block;border:1px solid #c92a2a;color:#c92a2a;border-radius:4px;padding:1px 8px;font-size:12px}}
.tag.ok{{border-color:#2b8a3e;color:#2b8a3e}} @media print{{.noprint{{display:none}}}}</style></head><body>
<h1>{T['org']} – {T['title'].format(y=year)}</h1>
<p class="small">{T['meta'].format(st=station, d=dt.date.today().strftime('%d/%m/%Y'))} · {pub}</p>
<h2>{T['s1']}</h2>
<div class="kpi">
<div class="k">{T['k_mean'].format(y=year)}<b>{r['D_mean']:.4f}° E</b><span class="n">{r['D_dms']}</span></div>
<div class="k">{T['k_rate'].format(p=year - 1)}<b>{rate_s}</b>{T['per_year']}{'' if prev.empty else f" · <span class='n'>{prev.iloc[0]['D_mean']:.4f}°</span> {T['in_prev'].format(p=year - 1)}"}</div>
<div class="k">{T['k_days']}<b>{int(r['n_days'])} / {int(r['n_readings'])}</b>{T['std']} <span class="n">{0 if pd.isna(r['D_std']) else r['D_std'] * 60:.1f}'</span></div>
<div class="k">{T['k_pub'].format(n=year + 1)}<b>{E.fmt_dm(r['D_mean'])}</b><span class="n">{rate_s}</span> {T['per_year']}</div>
</div>
<h2>{T['s2']}</h2>
<table class="t"><tr>{''.join(f'<th>{c}</th>' for c in T['m_cols'])}</tr>{mrows}</table>
<h2>{T['s3']}</h2>{imgs}
<h2>{T['s4']}</h2>{_table(tbl, T['a_cols'])}
<h2>{T['s5']}</h2>{fl_html}
<h2>{T['s6']}</h2><p>{html.escape(notes).replace(chr(10), '<br>') if notes else '—'}</p>
<h2>{T['s7']}</h2><p class="small">{T['method'].format(qc=html.escape(qc_text))}</p>
<p class="noprint small">{T['print_hint']}</p>
</body></html>"""
