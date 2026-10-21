import re

import win32api
import win32con
import win32job
import win32process

from .candidate import CLI_SHA256
from .errors import LabError
from .json_types import JsonObject
from .native_process import wait_empty
from .process_identity import process_identity


def reconcile_attempt(attempt) -> JsonObject:
    receipt = {"attemptId": attempt["attemptId"], "pid": attempt["pid"], "creationFileTime": attempt["creationFileTime"],
               "jobObjectName": attempt["jobObjectName"], "processNonce": attempt["processNonce"],
               "executableHash": attempt["executableHash"], "activeAfterCleanup": None}
    if attempt["pid"] is None:
        return receipt | {"activeAfterCleanup": 0, "reason": "never spawned"}
    nonce = attempt["processNonce"]
    if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f-]{36}", nonce) or attempt["jobObjectName"] != "Local\\VehicleLabRun-" + nonce or attempt["executableHash"] != CLI_SHA256:
        raise LabError("identity_mismatch", "untrusted persisted process identity; reconciliation refused")
    process = None
    job = None
    try:
        try:
            process = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, attempt["pid"])
        except win32api.error as error:
            if error.winerror != 87:
                raise
        same_process = False
        if process is not None:
            actual = process_identity(attempt["pid"], int(process))
            same_process = str(actual["creationFileTime"]) == attempt["creationFileTime"] and actual["executableHash"] == attempt["executableHash"]
            receipt["observedIdentity"] = actual
        try:
            job = win32job.OpenJobObject(win32job.JOB_OBJECT_ALL_ACCESS, False, attempt["jobObjectName"])
        except win32api.error as error:
            if error.winerror != 2:
                raise
        if job is not None:
            if same_process and not win32job.IsProcessInJob(process, job):
                raise LabError("identity_mismatch", "persisted root is outside its named Job")
            win32job.TerminateJobObject(job, 1)
            if not wait_empty(job):
                raise LabError("process_exit_unconfirmed", "recovery Job remains active")
        elif same_process and win32process.GetExitCodeProcess(process) == win32con.STILL_ACTIVE:
            raise LabError("process_exit_unconfirmed", "matching root alive but controlled Job unavailable")
        receipt.update(activeAfterCleanup=0, reason="controlled named Job empty; reused PID never terminated")
        return receipt
    finally:
        for handle in (process, job):
            if handle is not None:
                handle.Close()


def reconcile(store) -> list[JsonObject]:
    with store.connect() as db:
        if db.execute("SELECT 1 FROM model_calls WHERE state='dispatched'").fetchone():
            raise LabError("billing_unknown", "dispatched model call requires separate reconciliation; no automatic replay")
        attempts = db.execute("SELECT * FROM attempts WHERE state='running'").fetchall()
    receipts = [reconcile_attempt(attempt) for attempt in attempts]
    with store.connect(transaction=True) as db:
        for attempt, receipt in zip(attempts, receipts, strict=True):
            cancel = db.execute("SELECT cancelRequested FROM jobs WHERE jobId=?", (attempt["jobId"],)).fetchone()[0]
            state = "cancelled" if cancel else "interrupted"
            db.execute("UPDATE attempts SET state=? WHERE attemptId=? AND state='running'", (state, attempt["attemptId"]))
            db.execute("UPDATE jobs SET state=? WHERE jobId=? AND activeAttemptId=?", (state, attempt["jobId"], attempt["attemptId"]))
            store._event(db, attempt["jobId"], "managed_process_reconciled", receipt)
        db.execute("UPDATE leases SET ownerId=NULL,runId=NULL,leaseUntil=NULL WHERE resource IN ('solver','service')")
    return receipts
