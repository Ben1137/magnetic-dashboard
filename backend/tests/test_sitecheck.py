"""GEM 5-point site check: drift correction, gradient, status, API save/list/delete."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import sitecheck as SC  # noqa: E402

T0 = "2026-12-17T08:00:00"


def _r(c=45000.0, n=0, e=0, s=0, w=0, c2=None, minutes=(0, 2, 4, 6, 8, 10)):
    t = [f"2026-12-17T08:{m:02d}:00" for m in minutes]
    r = {"C": {"values": [c], "t": t[0]}, "N": {"values": [c + n], "t": t[1]}, "E": {"values": [c + e], "t": t[2]},
         "S": {"values": [c + s], "t": t[3]}, "W": {"values": [c + w], "t": t[4]}}
    if c2 is not None:
        r["C2"] = {"values": [c2], "t": t[5]}
    return r


def test_clean_site_passes_and_gradient():
    r = SC.evaluate(_r(n=2, s=-2, e=1, w=-1), distance_m=5, tol_nT=10)
    assert r["complete"] and r["status"] == "pass" and r["max_dF_nT"] == pytest.approx(2)
    assert r["gradient_nT_m"]["north"] == pytest.approx(0.4) and r["gradient_nT_m"]["east"] == pytest.approx(0.2)
    assert 0 < r["gradient_nT_m"]["azimuth_deg"] < 90


def test_anomaly_fails_and_marginal():
    assert SC.evaluate(_r(e=14), tol_nT=10)["status"] == "fail"
    r = SC.evaluate(_r(w=-8), tol_nT=10)
    assert r["status"] == "marginal" and r["worst"] == "W"
    assert r["dD_arcmin_max"] == pytest.approx(8 / 30170 * 180 / 3.141592653589793 * 60, rel=1e-6)


def test_linear_drift_is_removed():
    # the field rises 1 nT/min: each reading carries the drift, the closing centre shows +10 nT
    r = SC.evaluate(_r(n=2, e=4, s=6, w=8, c2=45010.0), tol_nT=10)
    assert r["drift_total_nT"] == pytest.approx(10)
    assert all(abs(x["dF_nT"]) < 1e-9 for x in r["rows"]) and r["status"] == "marginal"   # clean, but the field moved 10 nT
    r2 = SC.evaluate(_r(n=2, e=4, s=6, w=8), tol_nT=10)                                   # without C2 the drift looks like an anomaly
    assert r2["max_dF_nT"] == pytest.approx(8)


def test_incomplete_and_multi_values():
    r = SC.evaluate({"C": {"values": [45000]}, "N": {"values": [45001]}})
    assert not r["complete"] and r["missing"] == ["E", "S", "W"]
    rr = _r()
    rr["N"]["values"] = [45000, 45008]
    r = SC.evaluate(rr, tol_nT=10)
    assert r["points"]["N"]["mean"] == 45004 and "N" in r["unstable"]


from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
h = c.get("/api/health").json()


def test_api_evaluate():
    j = c.post("/api/gem/sitecheck/evaluate", json={"readings": _r(e=3), "distance_m": 5, "tol_nT": 10}).json()
    assert j["status"] == "pass"
    assert c.post("/api/gem/sitecheck/evaluate", json={"readings": {"X": {"values": [1]}}}).status_code == 422


@pytest.mark.skipif(not h.get("db_ok") or bool(h.get("schema_missing")), reason="no database")
def test_api_save_list_delete():
    body = {"readings": _r(n=12), "site": "TEST-SITE", "station": "BGY", "operator": "test", "date": "2026-12-17"}
    j = c.post("/api/gem/sitecheck", json=body).json()
    cid = j["check_id"]
    assert j["status"] == "fail"
    lst = c.get("/api/gem/sitecheck").json()
    assert any(x["check_id"] == cid and x["site"] == "TEST-SITE" for x in lst)
    one = c.get(f"/api/gem/sitecheck/{cid}").json()
    assert one["readings"]["N"]["values"] == [45012.0] and one["result"]["worst"] == "N"
    assert c.delete(f"/api/gem/sitecheck/{cid}").status_code == 200
    assert c.post("/api/gem/sitecheck", json={"readings": {"C": {"values": [1]}}}).status_code == 422
