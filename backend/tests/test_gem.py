"""Stage 7: GEM magnetometer parsing, disturbance check, reading match, sessions. DB part needs a loaded DB."""
import os
import sys

import pytest
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.deps import engine  # noqa: E402
from api.main import app  # noqa: E402
from core import gem as G  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})


def test_nt_arcmin_rule():
    # Amos: 10 nT ≈ 1' (at BGY H ≈ 30 170 nT it is 1.14')
    assert 1.0 < float(G.nT_to_arcmin(10)) < 1.2
    assert abs(float(G.arcmin_to_nT(G.nT_to_arcmin(7.3))) - 7.3) < 1e-9


def test_parse_and_windows():
    df = G.parse_gem(G.sample_file(disturbed=True, n=400))
    assert len(df) == 400 and "time" in df
    w = G.rolling_range(df, 600)
    iv = G.disturbed_intervals(df, w, 10)
    assert len(iv) == 1 and iv[0]["max_range_nT"] > 15
    quiet = G.parse_gem(G.sample_file(n=400))
    assert G.rolling_range(quiet, 600).max() < 10 and G.check_disturbance(quiet)["summary"]["status"] == "ok"


@pytest.mark.parametrize("header,name,exp", [("/GSM-19 2026-03-15", "x.txt", "2026-03-15"), ("/survey 15/03/2026", "x.txt", "2026-03-15"),
                                             ("/no date", "gem150326.txt", "2026-03-15"), ("/no date", "x.txt", None)])
def test_detect_date(header, name, exp):
    assert G.detect_date(header + "\n060000.0 45000.1 99", name) == exp


def test_check_endpoint_errors():
    r = c.post("/api/gem/check", files=[("files", ("bad.txt", b"hello\nworld", "text/plain"))]).json()
    assert r["files"][0]["error"]
    assert c.post("/api/gem/check", files=[("files", ("a.txt", b"1", "text/plain"))], data={"tol_nT": "0"}).status_code == 422


@pytest.mark.skipif(not c.get("/api/health").json().get("readings"), reason="no loaded database")
def test_session_roundtrip_and_reading_match():
    day = c.get("/api/readings", params={"year": 2026}).json()
    rd = next(r for r in day if not r["datetime"].endswith("00:00:00"))
    date, hhmm = rd["datetime"][:10], rd["datetime"][11:16]
    h = int(hhmm[:2]) + int(hhmm[3:]) / 60
    txt = G.sample_file(disturbed=True, n=1080, start_h=h - 1.5).replace("/time nT sq", f"/date {date}\n/time nT sq")
    name = "pytest_gem.txt"
    try:
        r = c.post("/api/gem/check", files=[("files", (name, txt.encode(), "text/plain"))]).json()
        f = r["files"][0]
        assert f["date"] == date and f["summary"]["window_status"] == "disturbed"
        m = [x for x in f["readings"] if x["obs_id"] == rd["obs_id"]][0]
        assert m["n_gem"] > 10 and m["status"] in ("marginal", "disturbed")   # the disturbance is centred on the reading
        s = c.post("/api/gem/commit", json={"batch_id": r["batch_id"], "files": [{"idx": 0, "date": date}]})
        assert s.status_code == 200, s.text
        sid = s.json()["session_ids"][0]
        assert c.post("/api/gem/commit", json={"batch_id": r["batch_id"], "files": [{"idx": 0, "date": date}]}).status_code == 409
        d = c.get(f"/api/gem/sessions/{sid}").json()
        assert d["summary"]["n"] == 1080 and d["summary"]["has_clock"] and d["intervals"]
        assert any(x["session_date"] == date and x["status"] == "disturbed" for x in c.get("/api/gem/days").json())
        assert c.get(f"/api/gem/sessions/{sid}/export").status_code == 200
        assert c.delete(f"/api/gem/sessions/{sid}").status_code == 200
    finally:
        with engine().begin() as cn:
            cn.execute(text("DELETE FROM geomag.gem_session WHERE source_file = :f"), {"f": name})
