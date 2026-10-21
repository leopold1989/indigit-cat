import argparse
import json
import sys
from pathlib import Path
from uuid import uuid4
from typing import assert_never

from .contracts import KINDS, canonical, parse
from .errors import LabError
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.mcp_lab")
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--offline", action="store_true", required=True)
    doctor.add_argument("--json", action="store_true")
    validate = commands.add_parser("validate")
    validate.add_argument("--kind", choices=KINDS, required=True)
    validate.add_argument("--input", type=Path, required=True)
    validate.add_argument("--json", action="store_true")
    campaign = commands.add_parser("campaign").add_subparsers(dest="action", required=True)
    create = campaign.add_parser("create")
    create.add_argument("--from", dest="template", type=Path, required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--json", action="store_true")
    migrate = campaign.add_parser("migrate")
    migrate.add_argument("--campaign", type=Path, required=True)
    migrate.add_argument("--to", type=int, choices=[1], required=True)
    migrate.add_argument("--json", action="store_true")
    status = commands.add_parser("status")
    status.add_argument("--campaign", type=Path, required=True)
    status.add_argument('--job-id')
    status.add_argument("--json", action="store_true")
    submit = commands.add_parser("submit-case")
    submit.add_argument("--campaign", type=Path, required=True)
    submit.add_argument("--input", type=Path, required=True)
    submit.add_argument("--idempotency-key", required=True)
    submit.add_argument("--json", action="store_true")
    cancel = commands.add_parser("cancel-job")
    cancel.add_argument("--campaign", type=Path, required=True)
    cancel.add_argument("--job-id", required=True)
    cancel.add_argument("--json", action="store_true")
    preflight = commands.add_parser('preflight-models')
    preflight.add_argument('--campaign', type=Path, required=True)
    preflight.add_argument('--json', action='store_true')
    from .runtime_cli import register
    register(commands)
    from .batch_cli import register as register_batches
    register_batches(commands)
    from .host_cli import register as register_host
    register_host(commands)
    from .schedule_cli import register as register_schedule
    register_schedule(commands)
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            from .doctor import run
            result = run()
            print(json.dumps(result, ensure_ascii=True))
            return 0 if result["ok"] else 4
        if args.command == "validate":
            document = parse(args.input.read_bytes(), args.kind)
            result = {"ok": True, "requestHash": document.sha256, "rawSha256": document.raw_sha256}
        elif args.command == "campaign" and args.action == "create":
            document = parse(args.template.read_bytes(), "campaign-1")
            data = document.data()
            data["campaignId"] = str(uuid4())
            data["purpose"] = args.name
            from .candidate import Candidate
            candidate = Candidate.capture()
            data["candidateId"] = candidate.digest
            document = parse(canonical(data), "campaign-1")
            folder = ROOT / "experiments/mcp-lab" / data["campaignId"]
            folder.mkdir(parents=True, exist_ok=False)
            target = folder / "campaign.json"
            with target.open("xb") as stream:
                stream.write(document.canonical)
                stream.flush()
                import os
                os.fsync(stream.fileno())
            store = Store(folder / "state.sqlite")
            migration = store.migrate()
            store.create_campaign(document)
            from .files import seal
            seal(folder / "candidate.json", candidate.identity)
            candidate.freeze_sources(folder)
            result = {"ok": True, "campaignFile": str(target), "campaignId": data["campaignId"], "migration": migration}
        else:
            document = parse(args.campaign.read_bytes(), "campaign-1")
            data = document.data()
            store = Store(args.campaign.parent / "state.sqlite")
            match args.command:
                case 'host':
                    from .host_cli import execute as execute_host
                    result = execute_host(args, store, data['campaignId'])
                case 'preflight-models':
                    from .model_preflight import run
                    result = run(document, store)
                case "status":
                    if args.job_id:
                        from .runtime_cli import scoped_job
                        from .artifact_access import get_job
                        scoped_job(store, data['campaignId'], args.job_id)
                        result = {'ok': True, **get_job(store, args.job_id)}
                    else:
                        from .control import status
                        result = {"ok": True, **status(store, data["campaignId"])}
                case "submit-case":
                    submitted = store.submit(data["campaignId"], args.idempotency_key, store.parse(args.input.read_bytes(), "scenario-1"))
                    result = {"ok": True, "jobId": submitted.job_id, "state": submitted.state,
                              "requestHash": submitted.request_hash, "deduplicated": submitted.deduplicated}
                case "cancel-job":
                    status_data = store.status(data["campaignId"])
                    if args.job_id not in {job["jobId"] for job in status_data["jobs"]}:
                        raise LabError("config_invalid", "job not in campaign")
                    result = {"ok": True, **store.cancel(args.job_id)}
                case "campaign":
                    result = {"ok": True, **store.migrate()}
                case "run-pending" | "serve" | "source-approve" | "issue-token" | "resume-job" | "replay-case" | 'replay':
                    from .runtime_cli import execute
                    result = execute(args, store, data["campaignId"])
                case 'run-batch' | 'resume' | 'report' | 'stop':
                    from .batch_cli import execute as execute_batch
                    result = execute_batch(args, store, data['campaignId'])
                case 'schedule':
                    from .schedule_cli import execute as execute_schedule
                    result = execute_schedule(args, store, data['campaignId'])
                case unexpected:
                    assert_never(unexpected)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (LabError, OSError) as error:
        body = {"ok": False, "error": {"code": error.code if isinstance(error, LabError) else "recording_failed",
                           "message": str(error)}}
        if isinstance(error, LabError) and error.diagnostic is not None:
            body["error"]["diagnostic"] = error.diagnostic
        print(json.dumps(body, ensure_ascii=True), file=sys.stderr)
        return error.exit_code if isinstance(error, LabError) else 7


if __name__ == "__main__":
    raise SystemExit(main())
