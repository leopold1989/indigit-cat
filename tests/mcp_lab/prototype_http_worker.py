import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from prototype_http_worker_types import (
    ProcessInvocation,
    Termination,
    WorkerRuntime,
)
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.json_types import JsonObject
from tools.mcp_lab.replay import run_replay
from tools.mcp_lab.runtime_store import attempt_job, bind_process, fail_attempt
from tools.mcp_lab.store_types import uid


class PosixPrototypeWorker:
    def __init__(self, runtime: WorkerRuntime):
        self.runtime = runtime
        self.store = runtime.store
        self.campaign_id = runtime.campaign_id
        self.candidate = runtime.candidate
        self.lease = runtime.lease
        self.limits = runtime.limits
        self.stop_event = threading.Event()
        self.interrupt_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="prototype-http-worker")
        self.failure = None

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        self.stop_event.set()
        self.interrupt_event.set()
        self.thread.join(10)
        if self.thread.is_alive():
            raise LabError("process_exit_unconfirmed", "prototype worker did not join")
        self.fail_owned_attempts()

    def interrupt_active(self) -> None:
        self.interrupt_event.set()

    def fail_owned_attempts(self) -> None:
        with self.store.connect() as db:
            attempts = [row[0] for row in db.execute(
                "SELECT attemptId FROM attempts "
                "WHERE ownerId=? AND fence=? AND state='running'",
                (self.lease.owner_id, self.lease.fence),
            )]
        for attempt in attempts:
            fail_attempt(
                self.store,
                self.lease,
                attempt,
                LabError("recording_failed", "prototype worker exited with active attempt"),
            )

    def _cancel_requested(self, job_id: str) -> bool:
        with self.store.connect() as db:
            row = db.execute(
                "SELECT cancelRequested FROM jobs WHERE jobId=?",
                (job_id,),
            ).fetchone()
        if row is None:
            raise LabError("config_invalid", "job disappeared during prototype execution")
        return bool(row[0])

    @staticmethod
    def _group_active(pid: int) -> bool:
        try:
            os.killpg(pid, 0)
        except ProcessLookupError:
            return False
        return True

    @staticmethod
    def _signal_group(pid: int, signal_number: int) -> None:
        try:
            os.killpg(pid, signal_number)
        except ProcessLookupError:
            return

    def _terminate(self, process: subprocess.Popen) -> None:
        self._signal_group(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=self.limits.cancel_grace_s)
        except subprocess.TimeoutExpired:
            self._signal_group(process.pid, signal.SIGKILL)
            process.wait()
        if self._group_active(process.pid):
            self._signal_group(process.pid, signal.SIGKILL)
            deadline = time.monotonic() + 1
            while self._group_active(process.pid) and time.monotonic() < deadline:
                time.sleep(.01)

    def _wait(self, process: subprocess.Popen, job_id: str) -> int:
        deadline = time.monotonic() + self.limits.process_timeout_s
        while True:
            try:
                return process.wait(timeout=self.limits.poll_s)
            except subprocess.TimeoutExpired:
                if self.interrupt_event.is_set():
                    self.interrupt_event.clear()
                    raise Termination("interrupted")
                if self.stop_event.is_set():
                    raise Termination("interrupted")
                if self._cancel_requested(job_id):
                    raise Termination("cancelled")
                if time.monotonic() >= deadline:
                    raise Termination("deadline_exceeded")
                self.store.heartbeat(self.lease)

    def _execute(self, request: ProcessInvocation) -> JsonObject:
        if self.interrupt_event.is_set():
            self.interrupt_event.clear()
            raise LabError("interrupted", "prototype worker interrupted")
        self.store.heartbeat(self.lease)
        stdout = request.folder / f"{request.label}.stdout.log"
        stderr = request.folder / f"{request.label}.stderr.log"
        with stdout.open("xb") as out, stderr.open("xb") as err:
            process = subprocess.Popen(
                request.argv,
                cwd=request.folder,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
                shell=False,
            )
            identity = {
                "pid": process.pid,
                "creationFileTime": str(time.time_ns()),
                "executable": str(Path(request.argv[0]).resolve()),
                "executableHash": sha256(Path(request.argv[0])),
                "jobObjectName": f"posix-process-group-{process.pid}",
                "processNonce": uid(),
            }
            bind_process(self.store, self.lease, request.attempt, identity)
            termination = None
            try:
                exit_code = self._wait(process, request.job_id)
            except Termination as stopping:
                termination = stopping.reason
                self._terminate(process)
                exit_code = process.returncode
            active = self._group_active(process.pid)
            receipt = {
                "argv": list(request.argv),
                "cwd": str(request.folder),
                "label": request.label,
                "identity": identity,
                "nativeExitCode": exit_code,
                "terminationReason": termination,
                "cancelGraceS": self.limits.cancel_grace_s,
                "complete": termination is None and exit_code == 0 and not active,
                "rootExitConfirmed": process.poll() is not None,
                "processGroupActive": active,
                "activeAfterCleanup": int(active),
            }
            seal(
                request.folder / f"{request.label}.process.json",
                canonical(receipt),
            )
        if active:
            raise LabError(
                "process_exit_unconfirmed",
                f"{request.label} process group remained active",
            )
        match termination:  # noqa: MATCH_OK
            case None:
                pass
            case "cancelled":
                raise LabError("cancelled", f"{request.label} cancelled")
            case "interrupted":
                raise LabError("interrupted", f"{request.label} interrupted")
            case "deadline_exceeded":
                raise LabError(
                    "deadline_exceeded",
                    f"{request.label} exceeded {self.limits.process_timeout_s} seconds",
                )
            case _:
                raise LabError("recording_failed", f"unknown termination: {termination}")
        self.store.heartbeat(self.lease)
        return receipt

    def run(self) -> None:
        attempt = None
        try:
            while not self.stop_event.is_set():
                self.store.heartbeat(self.lease)
                attempt = self.store.claim(self.campaign_id, self.lease)
                if attempt is None:
                    self.stop_event.wait(.02)
                    continue
                data = attempt_job(self.store, attempt)
                folder = (
                    self.store.path.parent
                    / "cases"
                    / data["caseId"]
                    / attempt
                ).resolve()
                folder.mkdir(parents=True, exist_ok=False)
                try:
                    seal(folder / "scenario.json", data["inputJson"])
                    seal(folder / "candidate.json", self.candidate.identity)
                    if data["operation"] == "replay_case":
                        run_replay(self, data, folder, attempt)
                    else:
                        from tools.mcp_lab.prototype_jobs import run_prototype_job
                        run_prototype_job(self, data, folder, attempt)
                except LabError as error:
                    fail_attempt(self.store, self.lease, attempt, error)
                except (OSError, ValueError) as error:
                    fail_attempt(
                        self.store,
                        self.lease,
                        attempt,
                        LabError("recording_failed", str(error)),
                    )
                except Exception as error:  # noqa: BROAD_EXCEPT_OK
                    message = f"{type(error).__name__}: {error}"
                    self.failure = message
                    fail_attempt(
                        self.store,
                        self.lease,
                        attempt,
                        LabError("recording_failed", message),
                    )
                    self.stop_event.set()
                    return
                attempt = None
        except Exception as error:  # noqa: BROAD_EXCEPT_OK
            self.failure = f"{type(error).__name__}: {error}"
            self.stop_event.set()

    def execute(self, argv: list[str], folder: Path, label: str,
                attempt: str, job_id: str) -> JsonObject:
        return self._execute(ProcessInvocation(
            tuple(argv), folder, label, attempt, job_id))
