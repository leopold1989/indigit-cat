import hashlib
import json
import math
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Final

from .errors import LabError
from .files import sha256
from .json_types import JsonObject

ROOT: Final = Path(__file__).resolve().parents[2]
SCENARIO_KIND: Final = "prototype-scenario-1"
CONFIG_ROOT: Final = ROOT / "tests/data/prototype"
CHECKS: Final = ("manifest.schema", "manifest.hash", "native.replay")
CAPABILITIES: Final = ("--model prototype", "--prototype-config", "--replay")
MAX_BYTES: Final = 262144
PathRunner = Callable[[list[str], Path, str], int]


@dataclass(frozen=True, slots=True)
class PrototypeScenario:
    canonical: bytes
    raw_sha256: str
    campaign_id: str
    case_id: str
    seed: int
    purpose: str
    config_relative: str
    config_sha256: str

    def data(self) -> JsonObject:
        return json.loads(self.canonical)


@dataclass(frozen=True, slots=True)
class PreparedInput:
    config: Path
    definition: Path
    config_sha256: str
    definition_sha256: str


def _pairs(pairs: list[tuple[str, object]]) -> JsonObject:  # noqa: OBJECT_OK
    result: JsonObject = {}
    for key, value in pairs:
        if key in result:
            raise LabError("schema_invalid", f"duplicate key: {key}")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise LabError("schema_invalid", f"nonfinite number: {value}")


def _normal(value: object) -> object:  # noqa: OBJECT_OK
    match value:  # noqa: MATCH_OK
        case float() if not math.isfinite(value):
            raise LabError("schema_invalid", "nonfinite number")
        case float() if value == 0:
            return 0
        case list():
            return [_normal(item) for item in value]
        case dict():
            return {key: _normal(item) for key, item in value.items()}
        case _:
            return value


def canonical(value: object) -> bytes:  # noqa: OBJECT_OK
    return (json.dumps(_normal(value), sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("ascii")


def decode(raw: bytes, max_bytes: int = MAX_BYTES) -> JsonObject:
    if len(raw) > max_bytes or raw.startswith(b"\xef\xbb\xbf"):
        raise LabError("schema_invalid", "prototype JSON exceeds limit or contains BOM")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise LabError("schema_invalid", str(error)) from error
    value = _normal(value)
    if not isinstance(value, dict):
        raise LabError("schema_invalid", "prototype scenario must be an object")
    return value


def _text(data: JsonObject, key: str, pattern: str | None = None) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value or "\x00" in value:
        raise LabError("schema_invalid", f"{key} must be nonempty text")
    if pattern is not None and not re.fullmatch(pattern, value, flags=re.ASCII):
        raise LabError("schema_invalid", f"{key} has invalid syntax")
    return value


def parse_scenario(raw: bytes) -> PrototypeScenario:
    data = decode(raw)
    required = {"schemaVersion", "campaignId", "caseId", "seed", "purpose", "prototypeConfig",
                "prototypeConfigSha256", "checks"}
    if set(data) != required:
        raise LabError("schema_invalid", f"prototype scenario fields differ: {sorted(set(data) ^ required)}")
    if data["schemaVersion"] != SCENARIO_KIND:
        raise LabError("version_unsupported", str(data["schemaVersion"]))
    uuid = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    campaign = _text(data, "campaignId", uuid)
    case = _text(data, "caseId", uuid)
    seed = data["seed"]
    if type(seed) is not int or not 0 <= seed <= 9007199254740991:
        raise LabError("schema_invalid", "seed outside safe integer domain")
    purpose = _text(data, "purpose")
    if len(purpose) > 2048:
        raise LabError("schema_invalid", "purpose exceeds byte/text budget")
    relative = _text(data, "prototypeConfig", r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
    path = PurePosixPath(relative)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts) or "\\" in relative:
        raise LabError("path_forbidden", "prototypeConfig must be a contained relative path")
    digest = _text(data, "prototypeConfigSha256", r"[0-9a-f]{64}")
    checks = data["checks"]
    if not isinstance(checks, list) or len(checks) != len(CHECKS) or list(checks) != list(CHECKS):
        raise LabError("schema_invalid", f"prototype checks must be exactly {list(CHECKS)}")
    return PrototypeScenario(canonical(data), hashlib.sha256(raw).hexdigest(), campaign, case, seed,
                             purpose, relative, digest)


def _inside(root: Path, relative: str) -> Path:
    candidate = root / PurePosixPath(relative)
    path = candidate.resolve()
    if candidate.is_symlink() or not path.is_relative_to(root.resolve()) or not path.is_file():
        raise LabError("path_forbidden", "prototype config must remain in the approved fixture root")
    return path


def _write_new(path: Path, raw: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()


def materialize_config(config_relative: str, config_sha256: str, folder: Path,
                       root: Path = CONFIG_ROOT) -> PreparedInput:
    source = _inside(root, config_relative)
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != config_sha256:
        raise LabError("artifact_corrupt", "prototype source config hash differs")
    config = decode(raw)
    if config.get("schema") != "prototype-joint-session-1":
        raise LabError("version_unsupported", "prototype session config schema")
    definition_name = config.get("definitionPath")
    if (not isinstance(definition_name, str) or "\\" in definition_name or
            PurePosixPath(definition_name).parent != PurePosixPath(".")):
        raise LabError("path_forbidden", "prototype definitionPath must be a bare contained filename")
    definition = _inside(source.parent, definition_name)
    definition_bytes = definition.read_bytes()
    declared = config.get("definitionSha256")
    if declared != hashlib.sha256(definition_bytes).hexdigest():
        raise LabError("artifact_corrupt", "prototype definition hash differs")
    folder.mkdir(parents=True, exist_ok=True)
    local_definition = folder / "prototype-definition.json"
    local_config = folder / "prototype-config.json"
    _require(not local_definition.exists() and not local_definition.is_symlink() and
             not local_config.exists() and not local_config.is_symlink(),
             "recording_failed", "prototype managed input already exists")
    _write_new(local_definition, definition_bytes)
    config["definitionPath"] = local_definition.name
    config_bytes = canonical(config)
    _write_new(local_config, config_bytes)
    return PreparedInput(local_config, local_definition, hashlib.sha256(config_bytes).hexdigest(),
                         hashlib.sha256(definition_bytes).hexdigest())


def materialize(scenario: PrototypeScenario, folder: Path, root: Path = CONFIG_ROOT) -> PreparedInput:
    return materialize_config(
        scenario.config_relative, scenario.config_sha256, folder, root)


def _require(condition: bool, code: str, message: str) -> None:
    if not condition:
        raise LabError(code, message)


def preflight(
    cli: Path,
    expected_sha256: str,
    required: tuple[str, ...] = CAPABILITIES,
) -> JsonObject:
    _require(cli.is_file() and not cli.is_symlink(), "dependency_missing", "prototype CLI missing")
    actual = sha256(cli)
    _require(actual == expected_sha256, "identity_mismatch", "prototype CLI hash differs")
    try:
        receipt = subprocess.run([str(cli), "--help"], cwd=ROOT, shell=False, check=False,
                                 capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        raise LabError("dependency_missing", "prototype CLI preflight could not execute") from error
    output = receipt.stdout + receipt.stderr
    _require(receipt.returncode == 0, "dependency_missing",
             f"prototype CLI help exit {receipt.returncode}")
    _require(all(token in output for token in required), "version_unsupported",
             "verified CLI lacks prototype solve/replay capability")
    return {"available": True, "binarySha256": actual, "helpExitCode": receipt.returncode,
            "capabilities": list(required), "scientificStatus": "unvalidated"}


def validate_output(scenario: PrototypeScenario, prepared: PreparedInput, folder: Path,
                    replay_exit: int) -> JsonObject:
    _require(replay_exit == 0, "replay_mismatch", f"native prototype replay exit {replay_exit}")
    manifest_path = folder / "trajectory.csv.manifest.json"
    csv_path = folder / "trajectory.csv"
    manifest = decode(manifest_path.read_bytes(), 1 << 20)
    expected = {"manifest_schema": "prototype-run-1", "csv_schema": "prototype-session-journal-1",
                "execution_status": "completed", "recording_status": "complete",
                "scientific_validation": "unvalidated", "scientific_acceptance": "EXCLUDED",
                "csv_file": "trajectory.csv"}
    for key, value in expected.items():
        _require(manifest.get(key) == value, "artifact_corrupt", f"prototype manifest {key}")
    config_bytes = prepared.config.read_bytes()
    definition_bytes = prepared.definition.read_bytes()
    _require(manifest.get("prototype_config") == config_bytes.decode("utf-8") and
             manifest.get("prototype_config_sha256") == hashlib.sha256(config_bytes).hexdigest(),
             "artifact_corrupt", "prototype manifest config bytes/hash differ")
    _require(manifest.get("prototype_definition") == definition_bytes.decode("utf-8") and
             manifest.get("prototype_definition_sha256") == hashlib.sha256(definition_bytes).hexdigest(),
             "artifact_corrupt", "prototype manifest definition bytes/hash differ")
    _require(manifest.get("csv_sha256") == sha256(csv_path) and
             manifest.get("csv_bytes") == csv_path.stat().st_size,
             "artifact_corrupt", "prototype CSV byte identity differs")
    steps = manifest.get("accepted_steps")
    _require(isinstance(steps, list) and manifest.get("csv_rows") == len(steps) + 1,
             "artifact_corrupt", "prototype accepted-step count differs")
    for index, step in enumerate(steps, start=1):
        _require(isinstance(step, dict) and step.get("accepted_step") == index and
                 re.fullmatch(r"[0-9a-f]{64}", str(step.get("snapshot_sha256", ""))) is not None,
                 "artifact_corrupt", "prototype accepted-step identity differs")
    return {"scenarioHash": hashlib.sha256(scenario.canonical).hexdigest(),
            "manifestSha256": sha256(manifest_path), "csvSha256": sha256(csv_path),
            "configSha256": prepared.config_sha256, "definitionSha256": prepared.definition_sha256,
            "rows": manifest["csv_rows"], "replayExitCode": replay_exit,
            "scientificStatus": "unvalidated", "scientificAcceptance": "EXCLUDED"}


def execute(scenario: PrototypeScenario, folder: Path, cli: Path, expected_sha256: str,
            run: PathRunner) -> JsonObject:
    preflight(cli, expected_sha256)
    prepared = materialize(scenario, folder)
    solve = run([str(cli), "--model", "prototype", "--prototype-config",
                 str(prepared.config), "--output", str(folder / "trajectory.csv")],
                folder, "solve")
    _require(solve == 0, "solver_failed", f"native prototype solve exit {solve}")
    replay = run([str(cli), "--replay", str(folder / "trajectory.csv.manifest.json")],
                 folder, "replay")
    return validate_output(scenario, prepared, folder, replay)


def _utc() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
