"""Generic export: the browser sends the table(s) it shows, the server returns a formatted .xlsx."""
from __future__ import annotations

import re
from urllib.parse import quote

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from core import export as X

router = APIRouter(prefix="/api/export", tags=["export"])

MAX_ROWS = 200_000


class Sheet(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    rows: list[dict]
    columns: list[str] | None = None   # column order; default = keys of the first row


class ExcelRequest(BaseModel):
    filename: str = Field("export", max_length=120)
    sheets: list[Sheet] = Field(min_length=1, max_length=20)
    rtl: bool = False


def _safe_sheet(name: str, used: set) -> str:
    s = re.sub(r"[\[\]:*?/\\]", "_", name)[:31] or "Sheet"
    base, i = s, 2
    while s in used:
        s = f"{base[:28]}_{i}"; i += 1
    used.add(s)
    return s


@router.post("/excel")
def excel(req: ExcelRequest):
    if sum(len(s.rows) for s in req.sheets) > MAX_ROWS:
        raise HTTPException(413, f"Too many rows (max {MAX_ROWS:,})")
    used: set = set()
    sheets = {}
    for s in req.sheets:
        df = pd.DataFrame(s.rows)
        if s.columns:
            df = df.reindex(columns=s.columns)
        sheets[_safe_sheet(s.name, used)] = df
    data = X.to_excel(sheets, rtl=req.rtl)
    fname = re.sub(r"[^\w\-. ]", "_", req.filename).strip() or "export"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}.xlsx"})
