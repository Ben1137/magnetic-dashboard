"""Annual product, year detail, publish, MEAS export, report. Needs a loaded DB."""
import io
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
pytestmark = pytest.mark.skipif(not c.get("/api/health").json().get("readings"), reason="no loaded database")


def test_product_rate_is_difference_of_means():
    a = c.get("/api/annual/product", params={"method": "none"}).json()["annual"]
    for prev, cur in zip(a, a[1:]):
        assert abs(cur["rate_prev_arcmin"] - (cur["D_mean"] - prev["D_mean"]) * 60) < 1e-9


def test_year_detail_has_models_and_readings():
    y = c.get("/api/annual/year/2025").json()
    assert y["readings"] and y["daily"]
    assert {m["model"] for m in y["models"]} >= {"WMMHR", "IGRF"}
    assert c.get("/api/annual/year/1950").status_code == 404


def test_meas_export_has_avg_sheets():
    r = c.get("/api/annual/export/meas.xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True)
    assert {"ANNUAL", "AVG2025", "DAILY", "ALL_READINGS"} <= set(wb.sheetnames)
    hdr = [x.value for x in next(wb["AVG2025"].iter_rows(max_row=1))]
    assert hdr[:7] == ["FILE", "DATE", "JULIAN DAY", "D", "M", "S", "DD"]


@pytest.mark.parametrize("lang,word", [("he", "דוח דקלינציה"), ("en", "annual report")])
def test_report_languages_and_escaping(lang, word):
    r = c.get("/api/annual/report/2025", params={"lang": lang, "notes": "<script>x</script>"})
    assert r.status_code == 200 and word in r.text
    assert "<script>x</script>" not in r.text


def test_publish_roundtrip():
    r = c.post("/api/annual/year/2024/publish", json={"approved_by": "pytest", "published": False})
    assert r.status_code == 200
    assert c.get("/api/annual/year/2024").json()["published"]["approved_by"] == "pytest"
