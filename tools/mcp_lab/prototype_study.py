import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from . import prototype_backend as backend
from .errors import LabError
from .files import sha256
from .json_types import JsonObject

STUDY_SCENARIO_KIND: Final = "prototype-study-scenario-1"
STUDY_CONFIG_SCHEMA: Final = "prototype-study-1"
STUDY_CHECKS: Final = ("study.manifest", "study.cases", "native.replay")
STUDY_CAPABILITIES: Final = (
    "--model prototype",
    "--prototype-config",
    "--prototype-study",
    "--replay",
)


@dataclass(frozen=True, slots=True)
class PrototypeStudyScenario:
    canonical: bytes
    raw_sha256: str
    campaign_id: str
    case_id: str
    purpose: str
    study_relative: str
    study_sha256: str


@dataclass(frozen=True, slots=True)
class PreparedStudy:
    study: Path
    config: Path
    definition: Path
    study_sha256: str
    config_sha256: str
    definition_sha256: str


def preflight(cli: Path, expected_sha256: str) -> JsonObject:
    capability = backend.preflight(cli, expected_sha256)
    try:
        receipt = subprocess.run(
            [str(cli), "--prototype-study"],
            cwd=backend.ROOT,
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise LabError(
            "dependency_missing",
            "prototype study preflight could not execute",
        ) from error
    output = receipt.stdout + receipt.stderr
    if (
        receipt.returncode != 2
        or "Missing prototype study value for --prototype-study" not in output
    ):
        raise LabError(
            "version_unsupported",
            "verified CLI lacks prototype study capability",
        )
    return {
        **capability,
        "probeExitCode": receipt.returncode,
        "capabilities": [*backend.CAPABILITIES, "--prototype-study"],
        "scientificStatus": "unvalidated",
    }


def parse_scenario(raw: bytes) -> PrototypeStudyScenario:
    data = backend.decode(raw)
    required = {
        "schemaVersion",
        "campaignId",
        "caseId",
        "purpose",
        "study",
        "studySha256",
        "checks",
    }
    if set(data) != required:
        raise LabError(
            "schema_invalid",
            f"prototype study scenario fields differ: {sorted(set(data) ^ required)}",
        )
    if data["schemaVersion"] != STUDY_SCENARIO_KIND:
        raise LabError("version_unsupported", str(data["schemaVersion"]))
    uuid = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    campaign = backend._text(data, "campaignId", uuid)
    case = backend._text(data, "caseId", uuid)
    purpose = backend._text(data, "purpose")
    if len(purpose) > 2048:
        raise LabError("schema_invalid", "purpose exceeds byte/text budget")
    relative = backend._text(
        data,
        "study",
        r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",
    )
    path = PurePosixPath(relative)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise LabError("path_forbidden", "study must be a contained relative path")
    digest = backend._text(data, "studySha256", r"[0-9a-f]{64}")
    checks = data["checks"]
    if checks != list(STUDY_CHECKS):
        raise LabError(
            "schema_invalid",
            f"prototype study checks must be exactly {list(STUDY_CHECKS)}",
        )
    return PrototypeStudyScenario(
        backend.canonical(data),
        hashlib.sha256(raw).hexdigest(),
        campaign,
        case,
        purpose,
        relative,
        digest,
    )


def materialize(
    scenario: PrototypeStudyScenario,
    folder: Path,
    root: Path = backend.CONFIG_ROOT,
) -> PreparedStudy:
    source = backend._inside(root, scenario.study_relative)
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != scenario.study_sha256:
        raise LabError("artifact_corrupt", "prototype study source hash differs")
    study = backend.decode(raw)
    required = {"schema", "prototypeConfig", "seed", "charge", "limits", "matrix"}
    if set(study) != required:
        raise LabError(
            "schema_invalid",
            f"prototype study fields differ: {sorted(set(study) ^ required)}",
        )
    if study["schema"] != STUDY_CONFIG_SCHEMA:
        raise LabError("version_unsupported", str(study["schema"]))
    config_relative = backend._text(
        study,
        "prototypeConfig",
        r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",
    )
    config_source = backend._inside(source.parent, config_relative)
    prepared = backend.materialize_config(
        config_relative,
        sha256(config_source),
        folder,
        source.parent,
    )
    study["prototypeConfig"] = prepared.config.name
    study_bytes = backend.canonical(study)
    study_path = folder / "study.json"
    backend._write_new(study_path, study_bytes)
    return PreparedStudy(
        study_path,
        prepared.config,
        prepared.definition,
        hashlib.sha256(study_bytes).hexdigest(),
        prepared.config_sha256,
        prepared.definition_sha256,
    )


def execute(
    scenario: PrototypeStudyScenario,
    folder: Path,
    cli: Path,
    expected_sha256: str,
    run: backend.PathRunner,
) -> JsonObject:
    from .prototype_study_validation import case_manifests, validate_output

    preflight(cli, expected_sha256)
    prepared = materialize(scenario, folder)
    study_folder = folder / "study"
    study_exit = run(
        [
            str(cli),
            "--prototype-study",
            str(prepared.study),
            "--output-dir",
            str(study_folder),
        ],
        folder,
        "study",
    )
    backend._require(study_exit == 0, "solver_failed", f"native study exit {study_exit}")
    manifest = backend.decode(
        (study_folder / "study.manifest.json").read_bytes(),
        1 << 20,
    )
    replay_exits = []
    for index, manifest_path in enumerate(case_manifests(study_folder, manifest)):
        replay_exits.append(
            run(
                [str(cli), "--replay", str(manifest_path)],
                folder,
                f"replay-{index:04d}",
            )
        )
    return validate_output(scenario, prepared, folder, replay_exits)
