import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from .contracts import JsonObject
from .errors import LabError
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def packages(manifest_path: Path | None = None) -> JsonObject:
    base = Path(__file__).parent
    manifest = json.loads((manifest_path or base / "runtime-packages.json").read_bytes())
    actual_hash = hashlib.sha256((base / "requirements-win-cp312.lock").read_bytes()).hexdigest()
    if actual_hash != manifest["lockSha256"]:
        raise LabError("dependency_missing", "dependency lock hash mismatch")
    results = []
    for package in manifest["packages"]:
        try:
            dist = importlib.metadata.distribution(package["name"])
        except importlib.metadata.PackageNotFoundError as error:
            raise LabError("dependency_missing", str(error)) from error
        if dist.version != package["version"]:
            raise LabError("dependency_missing", f'{package["name"]}: expected {package["version"]}, observed {dist.version}')
        license_files = []
        for entry in dist.files or []:
            if "license" in str(entry).lower() or "copying" in str(entry).lower():
                location = dist.locate_file(entry)
                if location.is_file():
                    license_files.append({"file": str(entry), "sha256": hashlib.sha256(location.read_bytes()).hexdigest()})
        license_label = dist.metadata.get("License-Expression") or dist.metadata.get("License") or package["license"]
        if not license_files and not license_label:
            raise LabError("dependency_missing", f'{package["name"]}: license evidence missing')
        results.append({"name": package["name"], "version": dist.version, "license": license_label,
                        "licenseFiles": license_files, "wheelSha256": package["sha256"]})
    return {"status": "pass", "lockSha256": actual_hash, "packages": results}


def job_object_probe() -> JsonObject:
    import win32api
    import win32con
    import win32event
    import win32job
    import win32process

    from .process_identity import process_identity
    nonce = str(uuid4())
    job_name = "Local\\VehicleLabDoctorJob-" + nonce
    job = win32job.CreateJobObject(None, job_name)
    event_name = "Local\\VehicleLabDoctor-" + str(uuid4())
    ready = win32event.CreateEvent(None, True, False, event_name)
    process = thread = None
    ids = []
    identity_handles = []
    identities = []
    try:
        info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        info["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
        info["JobMemoryLimit"] = 2147483648
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
        child_code = ("import time,win32event,win32con;"
                      f"e=win32event.OpenEvent(win32con.EVENT_MODIFY_STATE,False,{event_name!r});"
                      "win32event.SetEvent(e);time.sleep(60)")
        code = ("import subprocess,sys,time,win32con;"
                f"p=subprocess.Popen([sys.executable,'-c',{child_code!r}],creationflags=win32con.CREATE_NO_WINDOW);"
                "time.sleep(60)")
        command = subprocess.list2cmdline([sys.executable, "-c", code])
        process, thread, pid, _ = win32process.CreateProcess(sys.executable, command, None, None, False,
            win32con.CREATE_SUSPENDED | win32con.CREATE_NO_WINDOW, None, str(ROOT), win32process.STARTUPINFO())
        win32job.AssignProcessToJobObject(job, process)
        win32process.ResumeThread(thread)
        if win32event.WaitForSingleObject(ready, 10000) != win32con.WAIT_OBJECT_0:
            raise LabError("job_object_unavailable", "nested child probe did not signal readiness")
        ids = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicProcessIdList)
        if len(ids) < 2 or pid not in ids:
            raise LabError("job_object_unavailable", f"expected owned parent and child tree, observed {ids}")
        allowed_executables = {Path(sys.executable).resolve(), (Path(sys.base_prefix) / "python.exe").resolve(),
                               (ROOT / "tools/.venv/Scripts/python.exe").resolve()}
        console_host = (Path(win32api.GetSystemDirectory()) / "conhost.exe").resolve()
        console_identity = json.loads(Path(__file__).with_name("windows-probe-identity.json").read_bytes())
        for owned_pid in ids:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, owned_pid)
            identity_handles.append(handle)
            identity = process_identity(owned_pid, int(handle))
            image = Path(identity["executable"]).resolve()
            if image == console_host and identity["executableHash"] == console_identity["consoleHostSha256"]:
                identity["kind"] = "windows-console-host"
            elif image in allowed_executables:
                identity["kind"] = "python-runtime-or-venv-launcher"
            else:
                raise LabError("job_object_unavailable", f"unexpected owned image identity: {identity}")
            identities.append(identity | {"jobObjectName": job_name, "processNonce": nonce})
        win32job.TerminateJobObject(job, 1)
        if win32event.WaitForSingleObject(process, 5000) != win32con.WAIT_OBJECT_0:
            raise LabError("job_object_unavailable", "owned parent exit unconfirmed")
        if win32event.WaitForSingleObject(job, 5000) != win32con.WAIT_OBJECT_0:
            raise LabError("job_object_unavailable", "owned tree exit unconfirmed")
        active = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation)["ActiveProcesses"]
        if active != 0:
            raise LabError("job_object_unavailable", "job remains active")
        for identity, handle in zip(identities, identity_handles, strict=True):
            identity["exitConfirmed"] = win32event.WaitForSingleObject(handle, 5000) == win32con.WAIT_OBJECT_0
            identity["exitCode"] = win32process.GetExitCodeProcess(handle)
            if not identity["exitConfirmed"] or identity["exitCode"] == win32con.STILL_ACTIVE:
                raise LabError("job_object_unavailable", "owned identity exit unconfirmed")
        return {"status": "pass", "ownedPids": ids, "activeAfterCleanup": active,
                "memoryBytes": info["JobMemoryLimit"], "killOnClose": True, "nestedAssignment": True,
                "logicalPythonCommands": 2, "actualOsProcessCount": len(ids), "identities": identities}
    except win32api.error as error:
        raise LabError("job_object_unavailable", str(error)) from error
    finally:
        if process is not None:
            if win32process.GetExitCodeProcess(process) == win32con.STILL_ACTIVE:
                win32process.TerminateProcess(process, 1)
            win32job.TerminateJobObject(job, 1)
            win32event.WaitForSingleObject(process, 5000)
        for handle in (*identity_handles, thread, process, ready, job):
            if handle is not None:
                handle.Close()


async def sdk_probe() -> JsonObject:
    import httpx2
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client
    from mcp.server import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings

    server = MCPServer("foundation-doctor")
    allowed_hosts = ["127.0.0.1:8765", "localhost:8765"]
    allowed_origins = ["http://127.0.0.1:8765", "http://localhost:8765"]
    app = server.streamable_http_app(json_response=True, stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts, allowed_origins=allowed_origins))
    observed = []
    wire_requests = []

    async def capture(request: httpx2.Request) -> None:
        body = await request.aread()
        if body:
            data = json.loads(body)
            wire_requests.append(request)
            observed.append({"method": data.get("method"), "sessionHeader": request.headers.get("Mcp-Session-Id"),
                             "protocolHeader": request.headers.get("MCP-Protocol-Version")})

    async with app.router.lifespan_context(app):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), trust_env=False,
                timeout=httpx2.Timeout(connect=5, read=10, write=10, pool=5),
                event_hooks={"request": [capture]}) as http:
            async with Client(streamable_http_client("http://127.0.0.1:8765/mcp", http_client=http)) as client:
                protocol = client.protocol_version
                await client.list_tools()
            original = wire_requests[0]
            payload = await original.aread()
            host_rejection = await http.post(str(original.url), headers=dict(original.headers) | {"host": "untrusted.invalid:8765"}, content=payload)
            origin_rejection = await http.post(str(original.url), headers=dict(original.headers) | {"origin": "https://untrusted.invalid"}, content=payload)
            if host_rejection.status_code != 421 or origin_rejection.status_code != 403:
                raise LabError("version_unsupported", "SDK Host/Origin protection not active")
    if protocol != "2026-07-28" or not any(r["method"] == "server/discover" for r in observed):
        raise LabError("version_unsupported", f"modern discover not observed: {protocol}")
    if any(r["method"] == "initialize" or r["sessionHeader"] is not None for r in observed):
        raise LabError("version_unsupported", "legacy handshake/header observed in modern diagnostic")
    return {"status": "pass", "protocol": protocol, "transport": "SDK httpx2 ASGI diagnostic only", "requests": observed,
            "hostRejection": host_rejection.status_code, "originRejection": origin_rejection.status_code,
            "allowedHosts": allowed_hosts, "allowedOrigins": allowed_origins, "dnsRebindingProtection": True}


def run(*, offline: bool = True) -> JsonObject:
    import anyio

    checks = {}
    failed = False
    for name, action in {
        "python": lambda: {"status": "pass" if platform.python_version() == "3.12.6" else "failed",
                           "version": platform.python_version(), "executable": sys.executable},
        "packages": packages,
        "jobObject": job_object_probe,
        "protocol": lambda: anyio.run(sdk_probe),
        "sqlite": sqlite_probe,
        "vehicleCli": cli_probe,
        "codexCli": codex_cli_probe,
    }.items():
        try:
            checks[name] = action()
            failed |= checks[name]["status"] == "failed"
        except (LabError, OSError, ImportError, sqlite3.Error, ExceptionGroup) as error:
            failed = True
            checks[name] = {"status": "failed", "error": str(error)}
    for name in ("applicationHttpServer", "hostCodexLegacy", "identity", "isolation", "heartbeat", "live"):
        checks[name] = {"status": "not_run", "reason": "outside foundation unit; offline doctor never invokes models"}
    checks["disk"] = {"status": "pass", "freeBytes": shutil.disk_usage(ROOT).free,
                       "note": "free-space observation; campaign reservations belong to runner"}
    return {"ok": not failed, "offline": offline, "checks": checks, "scientificStatus": "unvalidated"}


def sqlite_probe() -> JsonObject:
    with tempfile.TemporaryDirectory(prefix="vehicle-lab-doctor-") as folder:
        store = Store(Path(folder) / "state.sqlite")
        migration = store.migrate()
        with store.connect() as db:
            pragmas = {name: db.execute(f"PRAGMA {name}").fetchone()[0] for name in (
                "journal_mode", "foreign_keys", "busy_timeout", "synchronous", "user_version", "integrity_check")}
        if pragmas != {"journal_mode": "wal", "foreign_keys": 1, "busy_timeout": 5000,
                      "synchronous": 2, "user_version": 1, "integrity_check": "ok"}:
            raise LabError("recording_failed", f"SQLite configuration mismatch: {pragmas}")
    return {"status": "pass", "version": sqlite3.sqlite_version, "pragmas": pragmas,
            "migrationBackupHash": migration["sha256"], "temporaryDirectoryRemoved": not Path(folder).exists()}


def cli_probe() -> JsonObject:
    cli = ROOT / "build/vehicle_cli.exe"
    if not cli.is_file():
        raise LabError("dependency_missing", f"CLI missing: {cli}")
    result = subprocess.run([str(cli), "--help"], capture_output=True, timeout=15, check=False)
    if result.returncode != 0 or b"--model" not in result.stdout + result.stderr:
        raise LabError("dependency_missing", f"CLI help failed: exit {result.returncode}")
    return {"status": "pass", "path": str(cli), "sha256": hashlib.sha256(cli.read_bytes()).hexdigest(),
            "helpExitCode": result.returncode, "candidateBuildVerified": False}


def codex_cli_probe(identity_path: Path | None = None) -> JsonObject:
    identity = json.loads((identity_path or Path(__file__).with_name("codex-cli.json")).read_bytes())
    cli = Path(os.environ["LOCALAPPDATA"]) / identity["localAppDataRelativePath"]
    if not cli.is_file():
        raise LabError("dependency_missing", "native Codex CLI executable missing")
    digest = hashlib.sha256(cli.read_bytes()).hexdigest()
    if digest != identity["sha256"]:
        raise LabError("dependency_missing", "native Codex CLI hash changed; explicit re-verification required")
    result = subprocess.run([str(cli), "--version"], capture_output=True, timeout=15, check=False)
    version = result.stdout.decode("utf-8", errors="strict").strip()
    if result.returncode != 0 or version != identity["versionOutput"]:
        raise LabError("dependency_missing", f"native Codex CLI version mismatch: {version}")
    return {"status": "pass", "path": str(cli), "sha256": digest, "version": version,
            "hostProtocol": "not_run", "modelInvocations": 0}
