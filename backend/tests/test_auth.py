"""Stage 8: login gate, roles, CSRF guard, lockout, launcher refusal. No database needed."""
import configparser
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api import __main__ as launcher  # noqa: E402
from api.main import app  # noqa: E402
from core import auth as AU  # noqa: E402

W = {"X-GeoMag": "1"}
PW = "correct-horse-battery"


@pytest.fixture()
def pwmode(monkeypatch):
    s = dict(mode="password", server="", domain="", allowed=["amos"], viewers=["omer"], session_hours=1.0,
             allow_plain_ldap=False, users={"amos": AU._hash(PW), "omer": AU._hash(PW), "stranger": AU._hash(PW)})
    monkeypatch.setattr(AU, "settings", lambda: s)
    monkeypatch.setattr(AU, "_secret_cache", b"test-secret-" * 4)
    monkeypatch.setattr(AU, "_fails", {})
    monkeypatch.setattr(AU, "audit", lambda *a, **k: None)
    return s


def login(c, user, pw=PW, **kw):
    return c.post("/api/auth/login", json={"user": user, "password": pw}, headers=W, **kw)


def test_mode_none_is_local_only():
    assert TestClient(app).get("/api/auth/me").json()["mode"] in ("none", "password", "ldap")
    if AU.settings()["mode"] == "none":
        far = TestClient(app, client=("10.1.2.3", 5555))
        assert far.get("/api/calc/models").status_code == 403
        assert far.get("/").status_code == 403


def test_login_flow_and_roles(pwmode):
    c = TestClient(app, client=("10.1.2.3", 5555))
    assert c.get("/api/calc/models").status_code == 401
    assert c.get("/").status_code == 200                       # the page (no data) loads, so the login screen can show
    assert c.get("/api/auth/me").json() == {"mode": "password", "user": None, "role": None, "ldap_domain": None}
    assert login(c, "amos", "wrong").status_code == 401
    assert login(c, "stranger").status_code == 401             # valid password but not in any list
    r = login(c, "MAPI\\Amos")
    assert r.status_code == 200 and r.json()["role"] == "editor"
    ck = r.headers["set-cookie"].lower()
    assert "httponly" in ck and "samesite=strict" in ck
    assert c.get("/api/calc/models").status_code == 200
    body = {"filename": "x", "sheets": [{"name": "a", "rows": [{"v": 1}]}]}
    assert c.post("/api/export/excel", json=body).status_code == 403                  # no custom header
    assert c.post("/api/export/excel", json=body, headers={**W, "Origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/export/excel", json=body, headers={**W, "Origin": "http://testserver"}).status_code == 200
    assert c.post("/api/auth/logout", headers=W).status_code == 200
    assert c.get("/api/calc/models").status_code == 401

    v = TestClient(app, client=("10.1.2.4", 5555))
    assert login(v, "omer").json()["role"] == "viewer"
    assert v.get("/api/calc/models").status_code == 200
    assert v.post("/api/export/excel", json=body, headers=W).status_code == 403


def test_tampered_and_revoked_tokens(pwmode):
    t = AU.make_token("amos", "editor")
    assert AU.read_token(t)["u"] == "amos"
    p, sig = t.split(".")
    assert AU.read_token(p[:-2] + "AA." + sig) is None
    assert AU.read_token(AU.make_token("amos", "editor", hours=-1)) is None
    pwmode["allowed"] = []; pwmode["users"].pop("amos")   # user removed -> the existing session stops working
    assert AU.read_token(t) is None


def test_lockout(pwmode):
    c = TestClient(app, client=("10.9.9.9", 1))
    for _ in range(AU.MAX_FAILS):
        assert login(c, "amos", "nope").status_code == 401
    r = login(c, "amos")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "locked"


def test_ldap_requires_list_and_ldaps(pwmode):
    pwmode.update(mode="ldap", server="ldap://dc01", allowed=["amos"])
    assert AU.check("amos", "x", "c")[1] == "ldap_config"            # plain ldap refused
    pwmode.update(server="ldaps://dc01", allowed=[], viewers=[])
    assert AU.check("amos", "x", "c")[1] == "ldap_config"            # empty lists never mean "everyone"
    assert AU.check("a b", "x", "c")[1] == "bad_user"
    assert AU.check("amos", "", "c")[1] == "missing"                  # empty password = anonymous bind, refused


def test_launcher_network_refusal():
    cp = configparser.ConfigParser()
    cp.read_string("[server]\nhost = 0.0.0.0\n")
    assert "login" in launcher.network_refusal(cp, "none", True)
    assert "public_names" in launcher.network_refusal(cp, "ldap", True)
    cp["server"]["public_names"] = "geophyse1"
    assert "HTTPS" in launcher.network_refusal(cp, "ldap", False)
    assert launcher.network_refusal(cp, "ldap", True) is None
    cp["server"]["allow_http"] = "yes"
    assert launcher.network_refusal(cp, "password", False) is None


def test_config_edit_keeps_comments(tmp_path, monkeypatch):
    f = tmp_path / "config.ini"
    f.write_text("; top comment\n[auth]\n; keep me\nmode = none\n", encoding="utf-8")
    monkeypatch.setattr(AU, "CONFIG_PATH", str(f))
    AU._set_option("auth", "mode", "ldap")
    AU._set_option("users", "amos", "h")
    AU._set_option("users", "amos", None)
    txt = f.read_text(encoding="utf-8")
    assert "; keep me" in txt and "mode = ldap" in txt and "amos" not in txt
