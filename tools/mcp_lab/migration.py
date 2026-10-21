import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

from .contracts import JsonObject
from .errors import LabError
from .store import uid


def migrate(path: Path) -> JsonObject:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 1:
            return {"version": 1, "alreadyApplied": True}
        if version != 0 or db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
            raise LabError("version_unsupported", "unknown/nonempty database; no automatic migration")
        backup = path.with_name(f"{path.name}.{uid()}.backup")
        with backup.open("xb"):
            pass
        with closing(sqlite3.connect(backup)) as target:
            db.backup(target)
        backup_hash = hashlib.sha256(backup.read_bytes()).hexdigest()
        db.execute("PRAGMA foreign_keys=ON")
        script = (Path(__file__).with_name("store.sql")).read_text(encoding="utf-8")
        try:
            db.executescript("BEGIN EXCLUSIVE;\n" + script + "\nPRAGMA user_version=1;")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise LabError("recording_failed", "migration FK check failed")
            db.execute("COMMIT")
        finally:
            if db.in_transaction:
                db.execute("ROLLBACK")
    return {"version": 1, "backup": str(backup), "sha256": backup_hash}
