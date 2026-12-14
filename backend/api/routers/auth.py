"""Login / logout / who-am-I. The gate itself is api.security.AuthMiddleware."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from core import auth as AU

router = APIRouter(prefix="/api/auth", tags=["auth"])

MESSAGES = {
    "missing": ("חסר שם משתמש או סיסמה", "User name or password missing"),
    "bad_user": ("שם משתמש לא תקין", "Invalid user name"),
    "locked": ("יותר מדי ניסיונות כושלים. נסו שוב בעוד 10 דקות", "Too many failed attempts. Try again in 10 minutes"),
    "denied": ("המשתמש אינו מורשה למערכת. פנו למנהל המערכת", "This user is not allowed. Ask the system administrator"),
    "bad_password": ("שם משתמש או סיסמה שגויים", "Wrong user name or password"),
    "ldap_config": ("הגדרת ההזדהות הארגונית חסרה (config.ini [auth])", "Org login is not configured (config.ini [auth])"),
    "ldap_down": ("אין חיבור לשרת ההזדהות הארגוני", "Cannot reach the org login server"),
}


class Login(BaseModel):
    user: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=512)


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


@router.get("/me")
def me(request: Request):
    s = AU.settings()
    u = getattr(request.state, "user", None)
    return {"mode": s["mode"], "user": u["u"] if u else None, "role": u["r"] if u else None,
            "ldap_domain": s["domain"] if s["mode"] == "ldap" else None}


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    s = AU.settings()
    if s["mode"] == "none":
        raise HTTPException(400, "Login is off (config.ini [auth] mode = none)")
    ok, code, role = AU.check(body.user, body.password, _client(request))
    if not ok:
        he, en = MESSAGES.get(code, ("שגיאה", "Error"))
        raise HTTPException(429 if code == "locked" else 503 if code in ("ldap_down", "ldap_config") else 401,
                            detail={"code": code, "he": he, "en": en})
    user = body.user.strip().split("\\")[-1].split("@")[0].lower()
    tok = AU.make_token(user, role)
    response.set_cookie(AU.COOKIE, tok, max_age=int(s["session_hours"] * 3600), httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/")
    return {"user": user, "role": role}


@router.post("/logout")
def logout(request: Request, response: Response):
    u = getattr(request.state, "user", None)
    if u:
        AU.revoke(u)
        AU.audit("logout", u["u"], _client(request))
    response.delete_cookie(AU.COOKIE, path="/")
    return {"ok": True}
