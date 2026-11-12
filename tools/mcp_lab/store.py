import hashlib
import json
import math
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

from .contracts import Document, JsonObject, canonical, parse, require_runnable
from .errors import LabError
from .store_types import Lease, Submission, uid, utc, require_active_campaign


class Store:
    def __init__(self, path: Path):
        self.path = path

    def parse(self, raw: bytes, kind: str, *, input_hash: str | None = None) -> Document:
        from .sources import approved_catalog
        return parse(raw, kind, catalog=approved_catalog(self), input_hash=input_hash)

    @contextmanager
    def connect(self, *, transaction: bool = False) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw", uri=True, timeout=5, isolation_level=None)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA busy_timeout=5000")
                db.execute("PRAGMA synchronous=FULL")
                if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    raise LabError("recording_failed", "SQLite WAL unavailable")
                if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                    raise LabError("version_unsupported", "database requires explicit migrate --to 1")
                if transaction:
                    db.execute("BEGIN IMMEDIATE")
                try:
                    yield db
                    if transaction:
                        db.execute("COMMIT")
                finally:
                    if db.in_transaction:
                        db.execute("ROLLBACK")
        except sqlite3.Error as error:
            code = "store_busy" if getattr(error, "sqlite_errorcode", None) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED} else "recording_failed"
            raise LabError(code, str(error), "store") from error

    def migrate(self) -> JsonObject:
        from .migration import migrate
        return migrate(self.path)

    @staticmethod
    def _event(db: sqlite3.Connection, entity: str, kind: str, body: JsonObject) -> None:
        raw = canonical(body)
        db.execute("INSERT INTO events(entityId,type,bodyHash,bodyJson,utc) VALUES(?,?,?,?,?)",
                   (entity, kind, hashlib.sha256(raw).hexdigest(), raw, utc()))

    def create_campaign(self, document: Document) -> None:
        config = parse(document.canonical, "campaign-1").data()
        with self.connect(transaction=True) as db:
            if db.execute("SELECT 1 FROM campaigns").fetchone():
                raise LabError("config_invalid", "one campaign per database")
            db.execute("INSERT INTO campaigns(campaignId,configHash,configJson,candidateId,status) VALUES(?,?,?,?, 'ready')",
                       (config["campaignId"], document.sha256, document.canonical, config["candidateId"]))
            self._event(db, config["campaignId"], "campaign_created", {"policyHash": hashlib.sha256(canonical(config["budgetPolicy"])).hexdigest()})

    @staticmethod
    def _campaign(db: sqlite3.Connection, campaign_id: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM campaigns WHERE campaignId=?", (campaign_id,)).fetchone()
        if row is None:
            raise LabError("config_invalid", "campaign not found")
        return row

    _runnable = staticmethod(require_active_campaign)

    def submit(self, campaign_id: str, key: str, document: Document) -> Submission:
        if not re.fullmatch(r"[\x21-\x7e]{1,128}", key):
            raise LabError("config_invalid", "idempotencyKey must be 1..128 printable ASCII")
        document = self.parse(document.canonical, document.kind)
        data = document.data()
        if document.kind != "prototype-scenario-1":
            require_runnable(document)
        if data["campaignId"] != campaign_id:
            raise LabError("config_invalid", "campaign mismatch")
        with self.connect(transaction=True) as db:
            campaign = self._campaign(db, campaign_id)
            prior = db.execute("SELECT * FROM operations WHERE campaignId=? AND operation='submit_case' AND idempotencyKey=?",
                               (campaign_id, key)).fetchone()
            if prior:
                if prior["payloadHash"] != document.sha256:
                    raise LabError("idempotency_conflict", "same key with different canonical input")
                state = db.execute("SELECT state FROM jobs WHERE jobId=?", (prior["resultId"],)).fetchone()[0]
                return Submission(prior["resultId"], state, document.sha256, True)
            self._runnable(campaign)
            queued = db.execute("SELECT count(*) FROM jobs WHERE campaignId=? AND state IN ('queued','running')", (campaign_id,)).fetchone()[0]
            limit = json.loads(campaign["configJson"])["resources"]["queueLimit"]
            if queued >= limit:
                raise LabError("queue_full", str(limit))
            if db.execute("SELECT 1 FROM jobs WHERE campaignId=? AND caseId=?", (campaign_id, data["caseId"])).fetchone():
                raise LabError("idempotency_conflict", "caseId requires a new explicit intent")
            op_id, job_id = uid(), uid()
            db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?)", (op_id, campaign_id, "submit_case", key, document.sha256, job_id))
            db.execute("INSERT INTO jobs(jobId,campaignId,caseId,operation,opId,inputHash,inputJson,state) VALUES(?,?,?,'submit_case',?,?,?,'queued')",
                       (job_id, campaign_id, data["caseId"], op_id, document.sha256, document.canonical))
            from .work_limits import bind_intent
            bind_intent(self, db, job_id, key)
            self._event(db, job_id, "submitted", {"inputHash": document.sha256, "catalogSha256": document.catalog_sha256})
            return Submission(job_id, "queued", document.sha256, False)

    def acquire(self, resource: str, campaign_id: str, owner_id: str, boot_id: str, *, now: float | None = None) -> Lease:
        stamp = time.time() if now is None else now
        with self.connect(transaction=True) as db:
            self._runnable(self._campaign(db, campaign_id))
            old = db.execute("SELECT * FROM leases WHERE resource=?", (resource,)).fetchone()
            if old and old["ownerId"]:
                raise LabError("paused", "lease occupied; expiry requires explicit process reconciliation")
            fence = old["fence"] + 1 if old else 1
            run_id = uid()
            db.execute("INSERT INTO leases VALUES(?,?,?,?,?,?,?) ON CONFLICT(resource) DO UPDATE SET ownerId=excluded.ownerId,runId=excluded.runId,fence=excluded.fence,leaseUntil=excluded.leaseUntil,heartbeatAt=excluded.heartbeatAt,bootId=excluded.bootId",
                       (resource, owner_id, run_id, fence, stamp + 30, stamp, boot_id))
            self._event(db, run_id, "lease_acquired", {"resource": resource, "fence": fence, "bootId": boot_id})
            return Lease(resource, owner_id, run_id, fence, boot_id)

    @staticmethod
    def _fence(db: sqlite3.Connection, lease: Lease, stamp: float) -> sqlite3.Row:
        row = db.execute("SELECT * FROM leases WHERE resource=?", (lease.resource,)).fetchone()
        if (not math.isfinite(stamp) or not row or row["ownerId"] != lease.owner_id or row["fence"] != lease.fence
                or row["runId"] != lease.run_id or row["bootId"] != lease.boot_id
                or stamp > row["leaseUntil"] or stamp < row["heartbeatAt"]):
            raise LabError("stale_fence", "owner/fence/boot/time mismatch")
        return row

    def heartbeat(self, lease: Lease, *, now: float | None = None) -> None:
        with self.connect(transaction=True) as db:
            stamp = time.time() if now is None else now
            self._fence(db, lease, stamp)
            db.execute("UPDATE leases SET heartbeatAt=?,leaseUntil=? WHERE resource=?", (stamp, stamp + 30, lease.resource))
            db.execute("UPDATE attempts SET heartbeatAt=?,leaseUntil=? WHERE ownerId=? AND fence=? AND state='running'",
                       (stamp, stamp + 30, lease.owner_id, lease.fence))

    def claim(self, campaign_id: str, lease: Lease, *, now: float | None = None) -> str | None:
        stamp = time.time() if now is None else now
        if lease.resource != "solver":
            raise LabError("stale_fence", "solver lease required")
        with self.connect(transaction=True) as db:
            self._fence(db, lease, stamp)
            self._runnable(self._campaign(db, campaign_id))
            if db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone():
                return None
            from .work_limits import allowance, scope_for, reserve_claim
            job = next((row for row in db.execute("SELECT * FROM jobs WHERE campaignId=? AND state='queued' AND cancelRequested=0 ORDER BY rowid", (campaign_id,))
                        if allowance(db, scope_for(db, row['jobId'])) > 0), None)
            if job is None:
                return None
            attempt_id = uid()
            reserve_claim(self, db, job['jobId'], attempt_id)
            ordinal = db.execute("SELECT count(*)+1 FROM attempts WHERE jobId=?", (job["jobId"],)).fetchone()[0]
            db.execute("INSERT INTO attempts(attemptId,jobId,ordinal,ownerId,fence,state,heartbeatAt,leaseUntil) VALUES(?,?,?,?,?,'running',?,?)",
                       (attempt_id, job["jobId"], ordinal, lease.owner_id, lease.fence, stamp, stamp + 30))
            db.execute("UPDATE jobs SET state='running',activeAttemptId=? WHERE jobId=?", (attempt_id, job["jobId"]))
            self._event(db, job["jobId"], "claimed", {"attemptId": attempt_id, "fence": lease.fence})
            return attempt_id

    def cancel(self, job_id: str) -> JsonObject:
        with self.connect(transaction=True) as db:
            job = db.execute("SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone()
            if job is None:
                raise LabError("config_invalid", "job not found")
            terminal = job["state"] in {"succeeded", "failed", "cancelled", "interrupted"}
            request_id = job["cancelRequestId"] or uid()
            if not terminal:
                state = "cancelled" if job["state"] == "queued" else job["state"]
                db.execute("UPDATE jobs SET cancelRequested=1,cancelRequestId=?,state=? WHERE jobId=?", (request_id, state, job_id))
                self._event(db, job_id, "cancel_requested", {"requestId": request_id})
                terminal = state == "cancelled"
            else:
                state = job["state"]
                if job["cancelRequestId"] is None:
                    db.execute("UPDATE jobs SET cancelRequestId=? WHERE jobId=?", (request_id, job_id))
            return {"requestId": request_id, "currentState": state, "terminalConfirmed": terminal}

    def publish(self, attempt_id: str, lease: Lease, record: Document, *, now: float | None = None) -> str:
        record = self.parse(record.canonical, "record-1", input_hash=record.data()["inputHash"])
        data = record.data()
        if data["executionStatus"] != "succeeded" or not data["artifacts"] or not all(a["complete"] for a in data["artifacts"]):
            raise LabError("recording_failed", "publish requires a complete record and artifacts")
        folder = self.path.parent / "cases" / data["caseId"] / attempt_id
        try:
            stored_record = self.parse((folder / "record.json").read_bytes(), "record-1", input_hash=data["inputHash"])
            if stored_record.sha256 != record.sha256:
                raise LabError("artifact_corrupt", "sealed record differs from publication")
            for artifact in data["artifacts"]:
                location = folder / artifact["relativeName"]
                if location.is_symlink() or location.resolve().parent != folder.resolve():
                    raise LabError("path_forbidden", "artifact must remain within owned attempt")
                with location.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if location.stat().st_size != artifact["bytes"] or digest != artifact["sha256"]:
                    raise LabError("artifact_corrupt", artifact["relativeName"])
        except OSError as error:
            raise LabError("artifact_corrupt", str(error)) from error
        stamp = time.time() if now is None else now
        with self.connect(transaction=True) as db:
            self._fence(db, lease, stamp)
            attempt = db.execute("SELECT * FROM attempts WHERE attemptId=?", (attempt_id,)).fetchone()
            if not attempt or lease.resource != "solver" or attempt["fence"] != lease.fence or attempt["ownerId"] != lease.owner_id or attempt["state"] != "running":
                raise LabError("stale_fence", "attempt no longer owned")
            job = db.execute("SELECT * FROM jobs WHERE jobId=?", (attempt["jobId"],)).fetchone()
            campaign = self._campaign(db, job["campaignId"])
            original = json.loads(job["inputJson"])
            if (data["attemptId"] != attempt_id or data["jobId"] != job["jobId"] or data["caseId"] != job["caseId"]
                    or data["campaignId"] != job["campaignId"] or data["inputHash"] != job["inputHash"] or data["candidateId"] != campaign["candidateId"]
                    or data["parameterSnapshot"] != original["parameters"] or data["modelMode"] != original["modelMode"]
                    or data["powertrain"] != original["powertrain"]):
                raise LabError("recording_failed", "record identity mismatch")
            state = "cancelled" if job["cancelRequested"] or campaign["cancelRequested"] else "succeeded"
            if state == "succeeded":
                self._runnable(campaign)
                for artifact in data["artifacts"]:
                    if artifact["jobId"] != job["jobId"] or artifact["attemptId"] != attempt_id:
                        raise LabError("recording_failed", "artifact ownership mismatch")
                    if artifact["computedBy"] != {k: data[k] for k in ("candidateId", "binaryHash", "inputHash")}:
                        raise LabError("recording_failed", "computedBy identity mismatch")
                    db.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)", (artifact["artifactId"], attempt_id,
                        artifact["relativeName"], artifact["sha256"], artifact["bytes"], 1, artifact["kind"]))
            db.execute("UPDATE jobs SET state=?,recordHash=? WHERE jobId=?", (state, record.sha256 if state == "succeeded" else None, job["jobId"]))
            db.execute("UPDATE attempts SET state=? WHERE attemptId=?", (state, attempt_id))
            self._event(db, job["jobId"], "published" if state == "succeeded" else "cancel_confirmed", {"recordHash": record.sha256})
            return state

    def recover_unspawned(self, lease: Lease, *, now: float | None = None) -> None:
        stamp = time.time() if now is None else now
        with self.connect(transaction=True) as db:
            old = db.execute("SELECT * FROM leases WHERE resource=?", (lease.resource,)).fetchone()
            if not old or old["fence"] != lease.fence or old["ownerId"] != lease.owner_id or old["runId"] != lease.run_id:
                raise LabError("stale_fence", "recovery token mismatch")
            if db.execute("SELECT 1 FROM attempts WHERE ownerId=? AND fence=? AND pid IS NOT NULL", (lease.owner_id, lease.fence)).fetchone():
                raise LabError("paused", "process identity must be reconciled by runner; no PID-only recovery")
            if db.execute("SELECT 1 FROM model_calls WHERE ownerId=? AND fence=? AND processIdentity IS NOT NULL", (lease.owner_id, lease.fence)).fetchone():
                raise LabError("paused", "model process identity requires runner reconciliation")
            for attempt in db.execute("SELECT * FROM attempts WHERE ownerId=? AND fence=? AND state='running' AND ?='solver'", (lease.owner_id, lease.fence, lease.resource)).fetchall():
                db.execute("UPDATE attempts SET state='interrupted' WHERE attemptId=?", (attempt["attemptId"],))
                db.execute("UPDATE jobs SET state='interrupted' WHERE jobId=?", (attempt["jobId"],))
            for call in db.execute("SELECT * FROM model_calls WHERE ownerId=? AND fence=? AND state='dispatched' AND ?='batch'", (lease.owner_id, lease.fence, lease.resource)).fetchall():
                db.execute("UPDATE model_calls SET state='unknown' WHERE callId=?", (call["callId"],))
                db.execute("UPDATE campaigns SET status='paused',reason='billing_unknown' WHERE campaignId=?", (call["campaignId"],))
                self._event(db, call["callId"], "billing_unknown", {"reason": "dispatched process response unconfirmed"})
            db.execute("UPDATE leases SET ownerId=NULL,runId=NULL,leaseUntil=NULL WHERE resource=?", (lease.resource,))
            self._event(db, lease.run_id, "unspawned_recovery", {"at": stamp, "fence": lease.fence})

    def resume_interrupted(self, job_id: str) -> None:
        with self.connect(transaction=True) as db:
            job = db.execute("SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone()
            if not job or job["state"] != "interrupted" or job["cancelRequested"]:
                raise LabError("config_invalid", "only uncancelled interrupted jobs may resume")
            self._runnable(self._campaign(db, job["campaignId"]))
            db.execute("UPDATE jobs SET state='queued',activeAttemptId=NULL WHERE jobId=?", (job_id,))
            self._event(db, job_id, "explicit_resume", {})

    def dispatch(self, campaign_id: str, lease: Lease, batch_no: int, role: str, stage: str, prompt_hash: str, intent_id: str, *, now: float | None = None) -> str:
        from .ledger import dispatch_call
        return dispatch_call(self, campaign_id, lease, batch_no, role, stage, prompt_hash, intent_id, now=now)

    def settle(self, call_id: str, lease: Lease, receipt_hash: str, usage: JsonObject | None, unknown_reason: str | None, *, completion_directory: Path | None = None, now: float | None = None) -> bool:
        from .ledger import settle_call
        return settle_call(self, call_id, lease, receipt_hash, usage, unknown_reason, completion_directory=completion_directory, now=now)

    def status(self, campaign_id: str) -> JsonObject:
        from .control import base_status
        return base_status(self, campaign_id)
