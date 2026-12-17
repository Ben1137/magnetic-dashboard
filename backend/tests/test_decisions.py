"""Two-way decisions in the DB: use / exclude / remove / restore per reading (file), the decision log,
and changes taken over from a re-imported MEAS workbook. Needs a loaded database; skipped otherwise."""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
h = c.get("/api/health").json()
pytestmark = pytest.mark.skipif(not h.get("db_ok") or not h.get("readings") or h.get("schema_missing"),
                                reason="no loaded database with the current schema")

FILE_ID = "pytest_dec_in1"


@pytest.fixture()
def reading():
    from api.deps import engine
    r = c.post("/api/observations", json={"date": "2019-06-02", "time": "06:10", "D": "4 29 0", "file_id": FILE_ID, "reading": 1})
    assert r.status_code == 200, r.text
    oid = next(x["obs_id"] for x in c.get("/api/readings", params={"year": 2019}).json() if x["file_id"] == FILE_ID)
    yield oid
    with engine().begin() as cn:
        cn.execute(text("DELETE FROM geomag.observation WHERE file_id=:f"), {"f": FILE_ID})


def _row(oid, year=2019):
    return next((x for x in c.get("/api/readings", params={"year": year}).json() if x["obs_id"] == oid), None)


def test_exclude_use_auto_with_reason_and_log(reading):
    assert c.patch(f"/api/observations/{reading}", json={"use": False, "reason": "G4 storm"}).status_code == 200
    r = _row(reading)
    assert r["use"] is False and r["use_override"] is False and "G4 storm" in r["flag_reason"]
    assert c.post("/api/observations/decide", json={"obs_ids": [reading], "action": "use"}).json()["changed"] == 1
    assert _row(reading)["use"] is True
    assert c.post("/api/observations/decide", json={"obs_ids": [reading], "action": "auto"}).json()["changed"] == 1
    assert _row(reading)["use_override"] is None
    log = c.get("/api/observations/log", params={"obs_id": reading}).json()
    assert [x["action"] for x in log] == ["auto", "use", "exclude"]
    assert log[-1]["reason"] == "G4 storm" and log[-1]["old"] == "auto" and log[-1]["new"] == "exclude"


def test_remove_hides_everywhere_and_restore(reading):
    n0 = len(c.get("/api/readings").json())
    assert c.post("/api/observations/decide", json={"obs_ids": [reading], "action": "remove", "reason": "duplicate"}).json()["changed"] == 1
    assert _row(reading) is None
    assert len(c.get("/api/readings").json()) == n0 - 1
    rm = c.get("/api/observations/removed").json()
    assert any(x["obs_id"] == reading and x["reason"] == "duplicate" for x in rm)
    # removing twice changes nothing
    assert c.post("/api/observations/decide", json={"obs_ids": [reading], "action": "remove"}).json()["changed"] == 0
    assert c.post("/api/observations/decide", json={"obs_ids": [reading], "action": "restore"}).json()["changed"] == 1
    assert _row(reading) is not None


def test_bad_action_is_422():
    assert c.post("/api/observations/decide", json={"obs_ids": [1], "action": "nuke"}).status_code == 422


def test_unknown_reading_404():
    assert c.patch("/api/observations/999999999", json={"use": False}).status_code == 404


def test_reimport_takes_over_excel_changes(reading):
    from api.deps import engine
    from core import db as DB
    from core.meas_loader import _row_obs
    row = _row_obs("BGY", pd.Timestamp("2019-06-02 06:10"), 4 + 29 / 60, file_id=FILE_ID, reading=1,
                   excluded=True, note="storm (Excel)", src_file="Meas.xlsx", sheet="AVG2019", row=5)
    st = {}
    assert DB.upsert_observations(engine(), pd.DataFrame([row]), "pytest Meas.xlsx", update_existing=True, stats=st) == 0
    assert st["updated"] == 1
    r = _row(reading)
    assert r["excluded"] is True and r["note"] == "storm (Excel)" and r["use"] is False
    assert c.get("/api/observations/log", params={"obs_id": reading}).json()[0]["action"] == "excel_update"
    # same workbook again: nothing changes
    st = {}
    DB.upsert_observations(engine(), pd.DataFrame([row]), "pytest Meas.xlsx", update_existing=True, stats=st)
    assert st["updated"] == 0


def test_stored_files_carry_decision():
    rows = c.get("/api/raw/stored").json()
    for r in rows[:5]:
        assert {"use_override", "removed", "in_mean", "flag_reason"} <= set(r)


def test_reimport_does_not_duplicate_reading_timed_from_raw_file(reading):
    """MEAS has the reading without a time; the DB has it with the time from its .in file -> same reading."""
    from api.deps import engine
    from core import db as DB
    from core.meas_loader import _row_obs
    row = _row_obs("BGY", pd.Timestamp("2019-06-02 00:00"), 4 + 29 / 60, file_id=FILE_ID.replace("_in1", "_in1"), reading=1,
                   src_file="Meas.xlsx", sheet="AVG2019", row=5)
    assert DB.upsert_observations(engine(), pd.DataFrame([row]), "pytest Meas.xlsx", update_existing=True) == 0
    assert sum(1 for x in c.get("/api/readings", params={"year": 2019}).json() if x["file_id"] == FILE_ID) == 1
