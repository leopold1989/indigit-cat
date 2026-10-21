import time
from pathlib import Path

from .candidate import Candidate
from .errors import LabError
from .service import Backend, serve
from .sources import approve_catalog
from .transport import issue_token
from .artifact_access import get_job
from .runtime_store import job
from .store import Store


def scoped_job(store: Store, campaign_id: str, job_id: str):
    try:
        data = job(store, job_id)
    except LabError as error:
        if error.code != 'config_invalid':
            raise
        raise LabError('auth_forbidden', 'job unavailable') from error
    if data['campaignId'] != campaign_id:
        raise LabError('auth_forbidden', 'job unavailable')
    return data


def register(commands):
    for name in ("run-pending", "serve", "source-approve", "issue-token", "resume-job", "replay-case", "replay"):
        parser = commands.add_parser(name)
        parser.add_argument("--campaign", type=Path, required=True)
        parser.add_argument("--json", action="store_true")
        if name == "serve":
            parser.add_argument('--host', choices=['127.0.0.1'], default='127.0.0.1')
            parser.add_argument("--port", type=int, default=8765)
            parser.add_argument("--token-file", action="append", type=Path, default=[])
        if name == "source-approve":
            parser.add_argument("--catalog", type=Path, required=True)
            parser.add_argument("--sha256", required=True)
        if name == "issue-token":
            parser.add_argument("--role", choices=["operator", "A", "B", "reader"], required=True)
        if name in {"resume-job", "replay-case", "replay"}:
            parser.add_argument("--job-id", required=True)
        if name in {'replay-case', 'replay'}:
            parser.add_argument("--idempotency-key", required=True)


def execute(args, store, campaign_id: str):
    match args.command:
        case "serve":
            serve(store, campaign_id, args.port, args.token_file)
            return {"ok": True, "stopped": True}
        case "run-pending":
            with Backend(store, campaign_id, Candidate.capture()) as backend:
                while not backend.stop.wait(.05):
                    states = store.status(campaign_id)["jobs"]
                    if not any(j["state"] in {"queued", "running"} for j in states) or backend.runner.work_limit.remaining() == 0:
                        break
                if backend.failure:
                    raise LabError("recording_failed", backend.failure)
            return {"ok": True, **store.status(campaign_id)}
        case "source-approve":
            return {"ok": True, **approve_catalog(store, args.catalog, args.sha256)}
        case "issue-token":
            path, _ = issue_token(store.path.parent / "credentials", campaign_id, args.role)
            return {"ok": True, "credentialFile": str(path), "role": args.role, "tokenPrinted": False}
        case "resume-job":
            scoped_job(store, campaign_id, args.job_id)
            store.resume_interrupted(args.job_id)
            return {"ok": True, "jobId": args.job_id, "state": "queued"}
        case "replay-case":
            from .replay import submit_replay
            scoped_job(store, campaign_id, args.job_id)
            return {"ok": True, **submit_replay(store, args.job_id, args.idempotency_key)}
        case 'replay':
            scoped_job(store, campaign_id, args.job_id)
            from .control import replay
            return replay(store, campaign_id, args.job_id, args.idempotency_key)
        case _:
            raise LabError("config_invalid", "unknown runtime command")
