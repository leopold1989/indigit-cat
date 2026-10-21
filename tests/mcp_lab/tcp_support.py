import socket
import threading
import time
from contextlib import contextmanager

import anyio
import uvicorn

from test_runner import runtime
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.service import Backend
from tools.mcp_lab.transport import issue_token
from tools.mcp_lab.contracts import canonical


@contextmanager
def tcp_service(testcase):
    root, store, campaign_id, runner = runtime(testcase)
    release(store, runner.lease)
    credentials = []
    tokens = {}
    for role in ("operator", "A", "B", "reader"):
        path, tokens[role] = issue_token(root / "credentials", campaign_id, role)
        credentials.append(path)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    errors = []
    backend = Backend(store, campaign_id, runner.candidate)
    try:
        yield from running_server(testcase, root, store, campaign_id, backend, listener, port, credentials, tokens, errors)
    finally:
        listener.close()
        for path in credentials:
            path.unlink()
        (root / "credentials").rmdir()
        with store.connect() as db:
            facts = {"runningAttempts": db.execute("SELECT count(*) FROM attempts WHERE state='running'").fetchone()[0],
                     "ownedLeases": db.execute("SELECT count(*) FROM leases WHERE ownerId IS NOT NULL").fetchone()[0],
                     "modelCalls": db.execute("SELECT count(*) FROM model_calls").fetchone()[0]}
        (root / "tcp-cleanup.json").write_bytes(canonical({"port": port,
            "workerJoined": backend.thread is None or not backend.thread.is_alive(),
            "credentialFilesDeleted": [p.name for p in credentials], "backendFailure": backend.failure, **facts}))


def running_server(testcase, root, store, campaign_id, backend, listener, port, credentials, tokens, errors):
    with backend:
        server = uvicorn.Server(uvicorn.Config(backend.app(port, credentials), host="127.0.0.1", port=port,
            log_level="warning", access_log=False, timeout_graceful_shutdown=3))

        async def run():
            await server.serve(sockets=[listener])

        def start():
            try:
                anyio.run(run)
            except (RuntimeError, OSError) as error:
                errors.append(str(error))

        thread = threading.Thread(target=start, name="mcp-lab-test-tcp")
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(.02)
            testcase.assertTrue(server.started, errors)
            yield root, store, campaign_id, backend, f"http://127.0.0.1:{port}/mcp", tokens
        finally:
            server.should_exit = True
            thread.join(7)
            (root / "tcp-server-cleanup.json").write_bytes(canonical({"port": port, "serverJoined": not thread.is_alive(),
                                                                     "errors": errors}))
            testcase.assertFalse(thread.is_alive(), "TCP server thread leaked")
            testcase.assertEqual(errors, [])
    testcase.assertIsNone(backend.failure)
