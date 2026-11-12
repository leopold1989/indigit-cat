import hashlib
import json
import os
import socket
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import anyio
import uvicorn

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CLI = ROOT / "build-mac-qt-default-sdk" / "vehicle_cli"
CLI = Path(os.environ.get("VEHICLE_CLI_BINARY", str(DEFAULT_CLI))).resolve()
if CLI.is_file():
    os.environ.setdefault("VEHICLE_CLI_BINARY", str(CLI))
    os.environ.setdefault("VEHICLE_CLI_SHA256",
                          hashlib.sha256(CLI.read_bytes()).hexdigest())

from mcp.server.transport_security import TransportSecuritySettings

from tools.mcp_lab import prototype_backend
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import campaign
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.replay import run_replay
from tools.mcp_lab.runtime_store import attempt_job, bind_process, fail_attempt, release
from tools.mcp_lab.service_api import build_server
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import uid
from tools.mcp_lab.transport import Gate, issue_token


class HttpTrace:
    def __init__(self, app):
        self.app = app
        self.responses = []

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        status = None

        async def traced_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, traced_send)
        finally:
            if status is not None:
                self.responses.append({
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                })


class PosixPrototypeWorker:
    def __init__(self, store: Store, campaign_id: str, candidate: Candidate,
                 lease):
        self.store, self.campaign_id, self.candidate, self.lease = (
            store, campaign_id, candidate, lease)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="prototype-http-worker")
        self.failure = None

    def start(self):
        self.thread.start()

    def close(self):
        self.stop_event.set()
        self.thread.join(10)
        if self.thread.is_alive():
            raise LabError("process_exit_unconfirmed", "prototype worker did not join")
        self.fail_owned_attempts()

    def fail_owned_attempts(self):
        with self.store.connect() as db:
            attempts = [row[0] for row in db.execute(
                "SELECT attemptId FROM attempts "
                "WHERE ownerId=? AND fence=? AND state='running'",
                (self.lease.owner_id, self.lease.fence),
            )]
        for attempt in attempts:
            fail_attempt(
                self.store, self.lease, attempt,
                LabError("recording_failed", "prototype worker exited with active attempt"),
            )

    def execute(self, argv, folder: Path, label: str, attempt: str, job_id: str):
        if self.stop_event.is_set():
            raise LabError("interrupted", "prototype worker stopping")
        self.store.heartbeat(self.lease)
        stdout = folder / f"{label}.stdout.log"
        stderr = folder / f"{label}.stderr.log"
        with stdout.open("xb") as out, stderr.open("xb") as err:
            process = subprocess.Popen(
                argv, cwd=folder, stdin=subprocess.DEVNULL, stdout=out,
                stderr=err, start_new_session=True, shell=False)
            identity = {
                "pid": process.pid,
                "creationFileTime": str(time.time_ns()),
                "executable": str(Path(argv[0]).resolve()),
                "executableHash": sha256(Path(argv[0])),
                "jobObjectName": f"posix-process-group-{process.pid}",
                "processNonce": uid(),
            }
            bind_process(self.store, self.lease, attempt, identity)
            try:
                exit_code = process.wait(timeout=120)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, 9)
                process.wait()
                raise LabError("deadline_exceeded", f"{label} exceeded 120 seconds")
        self.store.heartbeat(self.lease)
        receipt = {
            "argv": argv,
            "cwd": str(folder),
            "label": label,
            "identity": identity,
            "nativeExitCode": exit_code,
            "complete": exit_code == 0,
            "rootExitConfirmed": process.poll() is not None,
            "activeAfterCleanup": 0,
        }
        seal(folder / f"{label}.process.json", canonical(receipt))
        return receipt

    def run(self):
        attempt = None
        try:
            while not self.stop_event.is_set():
                self.store.heartbeat(self.lease)
                attempt = self.store.claim(self.campaign_id, self.lease)
                if attempt is None:
                    self.stop_event.wait(.02)
                    continue
                data = attempt_job(self.store, attempt)
                folder = (self.store.path.parent / "cases" / data["caseId"] /
                          attempt).resolve()
                folder.mkdir(parents=True, exist_ok=False)
                try:
                    seal(folder / "scenario.json", data["inputJson"])
                    seal(folder / "candidate.json", self.candidate.identity)
                    if data["operation"] == "replay_case":
                        run_replay(self, data, folder, attempt)
                    else:
                        from tools.mcp_lab.prototype_jobs import run_prototype
                        run_prototype(self, data, folder, attempt)
                except LabError as error:
                    fail_attempt(self.store, self.lease, attempt, error)
                except (OSError, ValueError) as error:
                    fail_attempt(self.store, self.lease, attempt,
                                 LabError("recording_failed", str(error)))
                except Exception as error:
                    message = f"{type(error).__name__}: {error}"
                    self.failure = message
                    fail_attempt(self.store, self.lease, attempt,
                                 LabError("recording_failed", message))
                    self.stop_event.set()
                    return
                attempt = None
        except Exception as error:
            self.failure = f"{type(error).__name__}: {error}"
            self.stop_event.set()


def _shutdown(service_root: Path, store, lease, worker, http_server,
              server_thread, listener, credentials, errors):
    cleanup_errors = []
    http_server.should_exit = True
    server_thread.join(7)
    if server_thread.is_alive():
        cleanup_errors.append("prototype MCP server thread did not stop")
    try:
        worker.close()
    except Exception as error:
        cleanup_errors.append(f"prototype worker close failed: {error}")
    try:
        release(store, lease)
    except Exception as error:
        cleanup_errors.append(f"prototype lease release failed: {error}")
    for credential in credentials:
        credential.unlink(missing_ok=True)
    credential_dir = service_root / "credentials"
    if credential_dir.exists() and not any(credential_dir.iterdir()):
        credential_dir.rmdir()
    listener.close()
    with store.connect() as db:
        cleanup = {
            "runningAttempts": db.execute(
                "SELECT count(*) FROM attempts WHERE state='running'").fetchone()[0],
            "ownedLeases": db.execute(
                "SELECT count(*) FROM leases WHERE ownerId IS NOT NULL").fetchone()[0],
            "jobs": db.execute("SELECT count(*) FROM jobs").fetchone()[0],
            "serverThreadAlive": server_thread.is_alive(),
            "workerThreadAlive": worker.thread.is_alive(),
            "serverErrors": list(errors),
            "workerError": worker.failure,
            "cleanupErrors": cleanup_errors,
            "scientificAcceptance": "EXCLUDED",
        }
    seal(service_root / "http-cleanup.json", canonical(cleanup))
    return cleanup, cleanup_errors


@contextmanager
def live_service(root: Path):
    root.mkdir(parents=True, exist_ok=False)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    store = Store(root / "state.sqlite")
    store.migrate()
    candidate = Candidate.capture()
    config = campaign()
    campaign_id = str(uuid4())
    config.update({
        "campaignId": campaign_id,
        "candidateId": candidate.digest,
        "purpose": "macOS prototype MCP HTTP end-to-end",
        "liveEnabled": True,
    })
    store.create_campaign(parse(canonical(config), "campaign-1"))
    backend_id = uid()
    lease = store.acquire("solver", campaign_id, backend_id, uid())
    worker = PosixPrototypeWorker(store, campaign_id, candidate, lease)
    credentials, tokens = [], {}
    for role in ("operator", "reader"):
        credential, token = issue_token(root / "credentials", campaign_id, role)
        credentials.append(credential)
        tokens[role] = token
    server = build_server(store, campaign_id, candidate, backend_id, uid())
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[f"127.0.0.1:{port}", f"localhost:{port}"],
        allowed_origins=[f"http://127.0.0.1:{port}", f"http://localhost:{port}"],
    )
    gate = Gate(server.streamable_http_app(
        json_response=True, max_request_body_size=262144,
        transport_security=security, host="127.0.0.1"),
        port=port, campaign_id=campaign_id, credentials=credentials)
    app = HttpTrace(gate)
    http_server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="warning",
        access_log=False, timeout_graceful_shutdown=3))
    errors = []

    def serve():
        try:
            async def run():
                await http_server.serve(sockets=[listener])
            anyio.run(run)
        except (OSError, RuntimeError) as error:
            errors.append(str(error))

    worker.start()
    server_thread = threading.Thread(target=serve, name="prototype-http-server")
    server_thread.start()
    deadline = time.monotonic() + 10
    while not http_server.started and server_thread.is_alive() and time.monotonic() < deadline:
        time.sleep(.02)
    if not http_server.started:
        raise LabError("recording_failed", f"prototype MCP server failed: {errors}")
    service = {
        "url": f"http://127.0.0.1:{port}/mcp",
        "campaignId": campaign_id,
        "candidateId": candidate.digest,
        "tokens": tokens,
        "store": store,
        "worker": worker,
        "root": root,
        "httpResponses": app.responses,
    }
    body_failed = False
    try:
        yield service
    except Exception:
        body_failed = True
        raise
    finally:
        cleanup, cleanup_errors = _shutdown(
            root, store, lease, worker, http_server, server_thread,
            listener, credentials, errors)
        if not body_failed:
            if errors:
                raise LabError("recording_failed", f"prototype MCP server error: {errors}")
            if worker.failure:
                raise LabError("recording_failed", f"prototype MCP worker error: {worker.failure}")
            if cleanup_errors:
                raise LabError("recording_failed", f"prototype cleanup failed: {cleanup_errors}")
            if cleanup["runningAttempts"] or cleanup["ownedLeases"]:
                raise LabError("recording_failed", f"prototype cleanup facts differ: {cleanup}")
