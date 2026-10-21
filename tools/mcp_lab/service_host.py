import socket
import threading
import time
from contextlib import contextmanager

import anyio
import uvicorn

from .candidate import Candidate
from .errors import LabError
from .service_identity import active_service


async def run_server(server, backend, sockets=None) -> None:
    async with anyio.create_task_group() as group:
        async def monitor():
            while not server.should_exit:
                with backend.store.connect() as db:
                    request = db.execute("SELECT 1 FROM events WHERE entityId=? AND type='service_stop_requested'", (backend.backend_id,)).fetchone()
                if request or backend.failure:
                    backend.stop.set()
                    server.should_exit = True
                    return
                await anyio.sleep(.05)
        group.start_soon(monitor)
        await server.serve(sockets=sockets)
        group.cancel_scope.cancel()


@contextmanager
def endpoint(store, campaign_id: str, *, required_port: int | None = None):
    candidate = Candidate.capture()
    descriptor = active_service(store)
    if descriptor:
        if descriptor['campaignId'] != campaign_id or descriptor['candidateId'] != candidate.digest:
            raise LabError('identity_mismatch', 'active service campaign/candidate mismatch')
        if required_port is not None and descriptor['port'] != required_port:
            raise LabError('backend_campaign_mismatch', 'active service port differs from sealed host configuration')
        yield descriptor
        return
    from .service import Backend
    with Backend(store, campaign_id, candidate) as backend, socket.socket() as listener:
        listener.bind(('127.0.0.1', 0 if required_port is None else required_port))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(backend.app(port, []), host='127.0.0.1', port=port,
            log_level='warning', access_log=False, timeout_graceful_shutdown=5))
        failures = []
        def run():
            try:
                anyio.run(run_server, server, backend, [listener])
            except (OSError, RuntimeError) as error:
                failures.append(str(error))
        thread = threading.Thread(target=run, name='mcp-lab-http')
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if failures or not thread.is_alive() or time.monotonic() > deadline:
                    raise LabError('recording_failed', 'HTTP service startup failed: ' + repr(failures))
                backend.stop.wait(.02)
            yield active_service(store)
        finally:
            server.should_exit = True
            thread.join(7)
            if thread.is_alive():
                raise LabError('process_exit_unconfirmed', 'HTTP worker remains active')
