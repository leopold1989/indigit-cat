import hashlib
from pathlib import Path

from .contracts import canonical
from .schema_build import CHECKS

ROOT = Path(__file__).resolve().parents[2]


def method_sources(check_id: str):
    files = ["tools/mcp_lab/oracle_methods.py", "tools/mcp_lab/oracles.py", "docs/design/DES-022.md",
             "docs/ACCEPTANCE_CONDITIONS.md"]
    if check_id == "convergence.smooth":
        files += ["tools/mcp_lab/convergence.py", "tools/mcp_lab/recording.py"]
    if check_id in {"record.integrity", "replay.native"}:
        files += ["tools/mcp_lab/runner.py", "tools/mcp_lab/recording.py", "tools/mcp_lab/native_process.py",
                  "tools/mcp_lab/windows_spawn.py", "tools/mcp_lab/csv-layouts.json"]
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}


def method_hash(check_id: str) -> str:
    return hashlib.sha256(canonical({"checkId": check_id, "version": 1, "sources": method_sources(check_id)})).hexdigest()


def registry():
    return {key: {"version": 1, "methodHash": method_hash(key), "sources": method_sources(key)} for key in CHECKS}
