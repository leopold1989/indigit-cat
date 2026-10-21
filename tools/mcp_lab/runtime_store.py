import time

from .contracts import Document, JsonObject, canonical
from .errors import LabError
from .store import Store
from .store_types import Lease


def job(store: Store, job_id: str) -> JsonObject:
    with store.connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone()
        if row is None:
            raise LabError("config_invalid", "job not found")
        return dict(row)


def attempt_job(store: Store, attempt_id: str) -> JsonObject:
    with store.connect() as db:
        row = db.execute("SELECT j.* FROM jobs j JOIN attempts a ON a.jobId=j.jobId WHERE a.attemptId=?", (attempt_id,)).fetchone()
        if row is None:
            raise LabError("config_invalid", "attempt not found")
        return dict(row)


def bind_process(store: Store, lease: Lease, attempt_id: str, identity: JsonObject) -> None:
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        changed = db.execute("UPDATE attempts SET pid=?,creationFileTime=?,executableHash=?,jobObjectName=?,processNonce=? WHERE attemptId=? AND ownerId=? AND fence=? AND state='running'",
            (identity["pid"], str(identity["creationFileTime"]), identity["executableHash"], identity["jobObjectName"],
             identity["processNonce"], attempt_id, lease.owner_id, lease.fence)).rowcount
        if changed != 1:
            raise LabError("stale_fence", "process attempt ownership lost")


def fail_attempt(store: Store, lease: Lease, attempt_id: str, error: LabError) -> str:
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        row = db.execute("SELECT j.* FROM jobs j JOIN attempts a ON a.jobId=j.jobId WHERE a.attemptId=?", (attempt_id,)).fetchone()
        state = "cancelled" if row["cancelRequested"] else "interrupted" if error.code == "interrupted" else "failed"
        db.execute("UPDATE attempts SET state=?,errorJson=? WHERE attemptId=? AND ownerId=? AND fence=?",
                   (state, canonical({"code": error.code, "message": error.message}), attempt_id, lease.owner_id, lease.fence))
        db.execute("UPDATE jobs SET state=? WHERE jobId=?", (state, row["jobId"]))
        store._event(db, row["jobId"], state, {"errorCode": error.code, "reason": error.message})
        return state


def release(store: Store, lease: Lease) -> None:
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        if db.execute("SELECT 1 FROM attempts WHERE ownerId=? AND fence=? AND state='running'", (lease.owner_id, lease.fence)).fetchone():
            raise LabError("paused", "cannot release active attempt")
        db.execute("UPDATE leases SET ownerId=NULL,runId=NULL,leaseUntil=NULL WHERE resource=?", (lease.resource,))
        store._event(db, lease.run_id, "lease_released", {})
