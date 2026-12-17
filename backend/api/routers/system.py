from fastapi import APIRouter

from api import __version__
from api.deps import engine
from core import config as CFG
from core import db as DB

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    """Liveness + database status (never raises: the UI shows the problem)."""
    out = {"version": __version__, "db_configured": CFG.db_url() is not None, "db_ok": False}
    if out["db_configured"]:
        try:
            st = DB.db_status(engine())
            out.update(db_ok=True, readings=st.get("readings"), raw_files=st.get("raw_files"),
                       points=st.get("points"), last_import=st.get("last_import"),
                       schema_missing=DB.missing_schema(engine()))
        except Exception as ex:
            out["db_error"] = str(ex).splitlines()[0]
    return out
