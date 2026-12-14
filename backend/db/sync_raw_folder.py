"""python db/sync_raw_folder.py [folder]   (default: [app] raw_folder in config.ini)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core import db as DB  # noqa
from core.config import read_config  # noqa
from core.sync import sync_folder  # noqa

folder = sys.argv[1] if len(sys.argv) > 1 else read_config().get("app", "raw_folder", fallback="")
if not folder or not os.path.isdir(folder):
    sys.exit(f"raw folder not found: {folder!r}  (set raw_folder in config.ini)")
print(sync_folder(DB.engine_from(), folder))
