import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from .contracts import canonical
from .examples_build import scenario
from .errors import LabError
from .json_types import JsonObject

ROOT = Path(__file__).resolve().parents[2]


class Evidence:
    def __init__(self, path: Path):
        self.path = path.resolve()
        self.path.mkdir(parents=True, exist_ok=False)
        self.receipts = []

    def run(self, label: str, argv: list[str], expected: int = 0, *, timeout_s: float = 180) -> JsonObject:
        env = os.environ.copy()
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", MCP_LAB_QA=str(self.path))
        stamp = datetime.now(UTC).isoformat()
        stdout_path, stderr_path = self.path / f"{label}.stdout", self.path / f"{label}.stderr"
        with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
            try:
                result = subprocess.run(argv, cwd=ROOT, env=env, stdout=stdout, stderr=stderr, check=False, timeout=timeout_s)
            except subprocess.TimeoutExpired:
                receipt = {'argv': argv, 'cwd': str(ROOT), 'startedAt': stamp, 'finishedAt': datetime.now(UTC).isoformat(),
                           'exitCode': None, 'expectedExitCode': expected, 'timeoutS': timeout_s, 'timedOut': True,
                           'stdoutSha256': hashlib.sha256(stdout_path.read_bytes()).hexdigest(),
                           'stderrSha256': hashlib.sha256(stderr_path.read_bytes()).hexdigest()}
                (self.path / f'{label}.command.json').write_bytes(canonical(receipt))
                raise
        receipt = {"argv": argv, "cwd": str(ROOT), "startedAt": stamp, "finishedAt": datetime.now(UTC).isoformat(),
                   "exitCode": result.returncode, "expectedExitCode": expected,
                   'timeoutS': timeout_s, 'timedOut': False,
                   "stdoutSha256": hashlib.sha256(stdout_path.read_bytes()).hexdigest(),
                   "stderrSha256": hashlib.sha256(stderr_path.read_bytes()).hexdigest()}
        self.receipts.append(receipt)
        with (self.path / f"{label}.command.json").open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, indent=2)
        if result.returncode != expected:
            raise LabError("recording_failed", f"{label}: exit={result.returncode}, expected={expected}; see {self.path}")
        print(f"{label}: exit={result.returncode}", flush=True)
        if stdout_path.read_bytes().startswith(b"{"):
            return json.loads(stdout_path.read_bytes())
        return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = Evidence(args.output)
    python = sys.executable
    base = [python, "-m", "tools.mcp_lab"]
    evidence.run("pip-check", [python, "-m", "pip", "check"])
    evidence.run("doctor", base + ["doctor", "--offline", "--json"])
    evidence.run("tests", [python, "-m", "unittest", "discover", "-s", "tests/mcp_lab", "-v"], timeout_s=600)
    created = evidence.run("campaign-create", base + ["campaign", "create", "--from", "tools/mcp_lab/examples/fixture-campaign.json",
        "--name", "foundation QA; no model or solver invocation", "--json"])
    config = created["campaignFile"]
    data = scenario()
    data["campaignId"] = created["campaignId"]
    input_path = evidence.path / "scenario.json"
    input_path.write_bytes(canonical(data))
    evidence.run("validate", base + ["validate", "--kind", "scenario-1", "--input", str(input_path), "--json"])
    submit = base + ["submit-case", "--campaign", config, "--input", str(input_path), "--idempotency-key", "cli-evidence", "--json"]
    first = evidence.run("submit", submit)
    second = evidence.run("resubmit", submit)
    if first["jobId"] != second["jobId"] or not second["deduplicated"]:
        raise LabError("idempotency_conflict", "CLI idempotency violated")
    data["seed"] = 99
    input_path = evidence.path / "conflict.json"
    input_path.write_bytes(canonical(data))
    evidence.run("conflict", base + ["submit-case", "--campaign", config, "--input", str(input_path), "--idempotency-key", "cli-evidence", "--json"], expected=5)
    evidence.run("cancel", base + ["cancel-job", "--campaign", config, "--job-id", first["jobId"], "--json"])
    evidence.run("status", base + ["status", "--campaign", config, "--json"])
    db_path = Path(config).parent / "state.sqlite"
    with sqlite3.connect(db_path) as db:
        with sqlite3.connect(evidence.path / "cli-state.sqlite") as target:
            db.backup(target)
        facts = {"jobs": db.execute("SELECT count(*) FROM jobs").fetchone()[0],
                 "state": db.execute("SELECT state FROM jobs").fetchone()[0],
                 "modelCalls": db.execute("SELECT count(*) FROM model_calls").fetchone()[0],
                 "integrity": db.execute("PRAGMA integrity_check").fetchone()[0]}
    if facts != {"jobs": 1, "state": "cancelled", "modelCalls": 0, "integrity": "ok"}:
        raise LabError("recording_failed", f"CLI database facts differ: {facts}")
    evidence.run("diff-check", ["git", "diff", "--check"])
    evidence.run("git-status", ["git", "status", "--short"])
    evidence.run("git-diff", ["git", "diff", "--", "docs/ENVIRONMENT.md", "tools/versions.json"])
    files = [p for parent in (ROOT / "tools/mcp_lab", ROOT / "tests/mcp_lab") for p in parent.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts]
    cleanup = []
    for parent in (ROOT / "tools/mcp_lab", ROOT / "tests/mcp_lab"):
        for cache in parent.rglob("__pycache__"):
            resolved = cache.resolve()
            if parent.resolve() not in resolved.parents:
                raise LabError("path_forbidden", "cache cleanup escaped owned scope")
            shutil.rmtree(resolved)
            cleanup.append(str(resolved))
    manifest = {"ok": True, "commands": len(evidence.receipts), "cliDatabaseFacts": facts,
                "campaignFile": config, "files": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                "cacheCleanup": cleanup, "scientificStatus": "unvalidated", "independentReview": "not_run"}
    from .qa_cleanup import audit
    manifest['resourceCleanup'] = audit(evidence.path)
    (evidence.path / "manifest.json").write_bytes(canonical(manifest))
    print(json.dumps(manifest, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
