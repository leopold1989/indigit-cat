import threading
from pathlib import Path

import anyio
import uvicorn
from mcp.server.transport_security import TransportSecuritySettings

from .candidate import ROOT, Candidate
from .contracts import canonical
from .errors import LabError
from .files import seal
from .recovery import reconcile
from .runner import Runner
from .runtime_store import release
from .service_api import build_server
from .store_types import uid
from .transport import Gate
from .windows_security import ServiceMutex, protect_directory


class Backend:
    def __init__(self, store, campaign_id: str, candidate: Candidate):
        self.store, self.campaign_id, self.candidate = store, campaign_id, candidate
        self.backend_id = uid()
        self.stop = threading.Event()
        self.failure = None
        self.thread = None
        self.runner = None
        self.generated_credentials = []
        self.mutex = ServiceMutex(ROOT / "experiments/mcp-lab")

    def __enter__(self):
        self.mutex.__enter__()
        try:
            self.candidate.check_binary()
            with self.store.connect() as db:
                campaign = self.store._campaign(db, self.campaign_id)
                if campaign["candidateId"] != self.candidate.digest:
                    raise LabError("identity_mismatch", "candidate changed since campaign freeze; create a new campaign")
            protect_directory(self.store.path.parent)
            from .service_identity import cleanup_stale_credentials
            cleanup_stale_credentials(self.store)
            receipts = reconcile(self.store)
            seal(self.store.path.parent / ("recovery-" + self.backend_id + ".json"), canonical(receipts))
            lease = self.store.acquire("solver", self.campaign_id, self.backend_id, uid())
            self.runner = Runner(self.store, self.campaign_id, self.candidate, lease, self.stop)
            self.thread = threading.Thread(target=self.work, name="mcp-lab-solver", daemon=False)
            self.thread.start()
            return self
        except (LabError, OSError):
            self.mutex.__exit__(None, None, None)
            raise

    def work(self) -> None:
        try:
            while not self.stop.is_set():
                with self.store.connect() as db:
                    status = self.store._campaign(db, self.campaign_id)
                if status['status'] not in {'ready', 'running'} or status['cancelRequested']:
                    self.stop.wait(.05)
                    self.store.heartbeat(self.runner.lease)
                    continue
                if self.runner.run_next() is None:
                    self.stop.wait(.05)
        except (LabError, OSError, ValueError) as failure:
            self.failure = str(failure)
            seal(self.store.path.parent / ("backend-failure-" + self.backend_id + ".json"), canonical({"error": self.failure}))
            self.stop.set()

    def app(self, port: int, credentials: list[Path]):
        from .service_identity import current_identity
        from .transport import issue_token
        from .contracts import decode
        credentials = list(credentials)
        roles = {decode(path.read_bytes())['role'] for path in credentials}
        for role in {'operator', 'A', 'B'} - roles:
            path, _ = issue_token(self.store.path.parent / 'service-credentials', self.campaign_id, role)
            self.generated_credentials.append(path)
            credentials.append(path)
        self.service_nonce = uid()
        server = build_server(self.store, self.campaign_id, self.candidate, self.backend_id, self.service_nonce)
        security = TransportSecuritySettings(enable_dns_rebinding_protection=True,
            allowed_hosts=[f"127.0.0.1:{port}", f"localhost:{port}"],
            allowed_origins=[f"http://127.0.0.1:{port}", f"http://localhost:{port}"])
        sdk_app = server.streamable_http_app(json_response=True, max_request_body_size=262144,
                                              transport_security=security, host="127.0.0.1")
        gate = Gate(sdk_app, port=port, campaign_id=self.campaign_id, credentials=credentials)
        with self.store.connect(transaction=True) as db:
            self.store._event(db, self.backend_id, 'service_online', {'backendId': self.backend_id,
                'campaignId': self.campaign_id, 'candidateId': self.candidate.digest, 'serviceNonce': self.service_nonce,
                'processIdentity': current_identity(), 'url': f'http://127.0.0.1:{port}/mcp', 'port': port,
                'credentialFiles': [str(path.resolve()) for path in credentials]})
        return gate

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(7)
            if self.thread.is_alive():
                raise LabError("process_exit_unconfirmed", "solver worker cleanup unconfirmed")
        if self.runner is not None and self.failure is None:
            release(self.store, self.runner.lease)
        with self.store.connect(transaction=True) as db:
            self.store._event(db, self.backend_id, 'service_offline', {'workerJoined': True})
        for path in self.generated_credentials:
            path.unlink()
        if self.generated_credentials and not any((self.store.path.parent / 'service-credentials').iterdir()):
            (self.store.path.parent / 'service-credentials').rmdir()
        seal(self.store.path.parent / ("cleanup-" + self.backend_id + ".json"), canonical({
            "workerJoined": self.thread is None or not self.thread.is_alive(), "failure": self.failure,
            "backendId": self.backend_id, "modelCalls": 0, "scientificStatus": "unvalidated"}))
        self.mutex.__exit__(exc_type, exc_value, traceback)


def serve(store, campaign_id: str, port: int, credentials: list[Path]) -> None:
    if not 1 <= port <= 65535:
        raise LabError("config_invalid", "port outside TCP range")
    with Backend(store, campaign_id, Candidate.capture()) as backend:
        config = uvicorn.Config(backend.app(port, credentials), host="127.0.0.1", port=port, log_level="warning",
                                access_log=False, timeout_graceful_shutdown=5)
        server = uvicorn.Server(config)
        from .service_host import run_server
        anyio.run(run_server, server, backend)
