"""Raw .in check/commit and manual observations. Needs the 6 sample files (GEOMAG_SAMPLES dir) and a loaded DB."""
import glob
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402
from core import raw_import as R  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
SAMPLES = sorted(glob.glob(os.path.join(os.environ.get("GEOMAG_SAMPLES", "/home/user/magdash/sample_data"), "bgy*.xlsx")))
needs_samples = pytest.mark.skipif(len(SAMPLES) < 6, reason="sample .in files not available")
needs_db = pytest.mark.skipif(not c.get("/api/health").json().get("readings"), reason="no loaded database")


@needs_samples
def test_formula_matches_meas_values():
    vals = {os.path.basename(p): R.parse_raw_file(open(p, "rb").read(), p)["D_dd"] for p in SAMPLES}
    assert abs(vals["bgy101126.in2.xlsx"] - 4.65201) < 1e-5
    assert abs(vals["bgy301126.in1.xlsx"] - 4.62021) < 1e-5


@needs_samples
def test_warnings_are_bilingual_and_coded():
    rows = [R.parse_raw_file(open(p, "rb").read(), p, "2026/11_10_11") for p in SAMPLES]   # 30/11 files in a 10/11 folder
    df = R.assign_dates(__import__("pandas").DataFrame(rows))
    w = [x for ws in df["warnings"] for x in ws]
    assert all({"code", "he", "en"} <= set(x) for x in w)
    assert any(x["code"] == "folder_mismatch" for x in w)
    assert df["blocking"].any()


@needs_samples
@needs_db
def test_check_upload_flags_renamed_twin():
    files = [("files", (os.path.basename(p), open(p, "rb").read())) for p in SAMPLES]
    j = c.post("/api/raw/check", files=files).json()
    by = {f["file"]: f for f in j["files"]}
    assert by["bgy301126.in3.xlsx"]["status"] == "renamed_twin" and by["bgy301126.in3.xlsx"]["blocking"]
    d = {x["date"]: x for x in j["daily"]}
    assert abs(d["2026-11-10"]["D_mean"] - 4.654306) < 1e-5
    assert abs(d["2026-11-30"]["D_mean"] - 4.618912) < 1e-5


@needs_db
def test_manual_observation_cycle():
    body = {"date": "2026-12-31", "time": "07:00", "D": "4 39 30", "file_id": "testobs311226in1", "observer": "pytest"}
    r = c.post("/api/observations", json=body)
    assert r.status_code == 200, r.text
    assert c.post("/api/observations", json=body).status_code == 409
    rows = [x for x in c.get("/api/readings", params={"year": 2026}).json() if x["file_id"] == "testobs311226in1"]
    oid = rows[0]["obs_id"]
    assert c.patch(f"/api/observations/{oid}", json={"use": False}).status_code == 200
    row = [x for x in c.get("/api/readings", params={"year": 2026}).json() if x["obs_id"] == oid][0]
    assert row["use"] is False and row["flag_reason_en"] == "Rejected manually"
    assert c.delete(f"/api/observations/{oid}").status_code == 200


def test_bad_angle_rejected():
    assert c.post("/api/observations", json={"date": "2026-12-31", "D": "abc"}).status_code in (422, 503)
