"""Workbench journal index; a separate database leaves the MCP schema untouched."""
from __future__ import annotations

from contextlib import closing, contextmanager
from pathlib import Path
import re
import sqlite3
from typing import Callable, Final, Iterator

from .contracts import ContractError, Document, Kind, digest, encoded, parse

APPLICATION_ID: Final = 1463964209
DDL: Final = '''
CREATE TABLE runs(run TEXT, generation INTEGER, raw BLOB NOT NULL, canonical BLOB NOT NULL,
 committed INTEGER, confirmed INTEGER, journal TEXT NOT NULL, pending BLOB,
 PRIMARY KEY(run,generation));
CREATE TABLE batches(run TEXT, generation INTEGER, id TEXT, first INTEGER NOT NULL,
 last INTEGER NOT NULL, raw BLOB NOT NULL, canonical BLOB NOT NULL, payload BLOB NOT NULL,
 ack BLOB NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(run,generation,id), UNIQUE(run,generation,first),
 FOREIGN KEY(run,generation) REFERENCES runs(run,generation));
'''


def idle(stage: str) -> None:
    """Default checkpoint does nothing; tests inject process barriers explicitly."""


class Store:
    """Connections are short lived; SQLite serializes each journal mutation."""

    def __init__(self, directory: Path, *, checkpoint: Callable[[str], None] = idle):
        self.directory = directory.resolve()
        self.path = self.directory / 'workbench-records-v1.sqlite3'
        self.checkpoint = checkpoint
        self.directory.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, isolation_level=None, timeout=5)) as db:
            app = db.execute('PRAGMA application_id').fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if app == 0 and not tables:
                db.executescript('BEGIN IMMEDIATE; ' + DDL +
                    f'PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version=1; COMMIT;')
            elif app != APPLICATION_ID or db.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise ContractError('VersionUnsupported', '', 'Not a workbench-records-v1 database; no implicit migration')

    @contextmanager
    def connect(self, *, transaction: bool = False) -> Iterator[sqlite3.Connection]:
        """Commit before yielding success to ACK callers; roll back exceptions."""
        try:
            with closing(sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True,
                    timeout=5, isolation_level=None)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('PRAGMA synchronous=FULL')
                if db.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
                    raise ContractError('RecordingFailed', '', 'SQLite WAL unavailable')
                if transaction:
                    db.execute('BEGIN IMMEDIATE')
                try:
                    yield db
                    if transaction:
                        self.checkpoint('before_commit')
                        db.execute('COMMIT')
                        self.checkpoint('after_commit')
                finally:
                    if db.in_transaction:
                        db.execute('ROLLBACK')
        except (sqlite3.Error, OSError) as exc:
            raise ContractError('RecordingFailed', '', str(exc)) from exc

    def create(self, run_id: str, generation: int, raw_run: bytes) -> None:
        """Store original request bytes; callers own continuation authorization."""
        document = parse(raw_run)
        if (document.kind != Kind.RUN or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', run_id)
                or type(generation) is not int or not 0 <= generation <= 2147483647):
            raise ContractError('InvalidType', '/runId', 'Run request and safe generation scope required')
        with self.connect(transaction=True) as db:
            prior = db.execute('SELECT canonical FROM runs WHERE run=? AND generation=?', (run_id, generation)).fetchone()
            if prior is not None:
                if prior['canonical'] != document.canonical:
                    raise ContractError('IdempotencyConflict', '/runId', 'Run input is immutable')
                return
            db.execute('INSERT INTO runs(run,generation,raw,canonical,journal) VALUES(?,?,?,?,?)',
                (run_id, generation, raw_run, document.canonical, document.sha256))

    @staticmethod
    def run(db: sqlite3.Connection, scope: tuple[str, int]) -> sqlite3.Row:
        row = db.execute('SELECT * FROM runs WHERE run=? AND generation=?', scope).fetchone()
        if row is None:
            raise ContractError('MissingValue', '/runId', 'Unknown run/generation')
        return row

    @staticmethod
    def chain(previous: str, batch: Document, payload: bytes) -> str:
        """A deterministic prefix hash binds input, batch identity and exact bytes."""
        return digest(encoded({'previous': previous, 'batchSha256': batch.sha256, 'payloadSha256': digest(payload)}))
