import csv
import hashlib
import io
import re
from pathlib import Path, PurePosixPath

from . import prototype_backend as backend
from .errors import LabError
from .files import sha256
from .json_types import Json, JsonObject
from .prototype_study import PreparedStudy, PrototypeStudyScenario


def _contained(root: Path, relative: Json) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise LabError("path_forbidden", "study artifact path is not a contained file")
    relative_path = PurePosixPath(relative)
    if relative_path.is_absolute() or any(
        part in {"", ".", ".."} for part in relative_path.parts
    ):
        raise LabError("path_forbidden", "study artifact path is not contained")
    candidate = root / relative_path
    path = candidate.resolve()
    if candidate.is_symlink() or not path.is_relative_to(root.resolve()) or not path.is_file():
        raise LabError("path_forbidden", "study artifact escaped the attempt folder")
    return path


def _artifact_paths(folder: Path, manifest: JsonObject) -> dict[str, Path]:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise LabError("artifact_corrupt", "study manifest has no artifacts")
    result: dict[str, Path] = {}
    for item in artifacts:
        if not isinstance(item, dict):
            raise LabError("artifact_corrupt", "study artifact entry is not an object")
        artifact_id = item.get("id")
        if not isinstance(artifact_id, str) or not artifact_id or artifact_id in result:
            raise LabError("artifact_corrupt", "study artifact identity differs")
        path = _contained(folder, item.get("path"))
        if path.stat().st_size != item.get("bytes") or sha256(path) != item.get("sha256"):
            raise LabError("artifact_corrupt", f"study artifact differs: {path.name}")
        result[artifact_id] = path
    return result


def case_manifests(folder: Path, manifest: JsonObject) -> list[Path]:
    artifacts = _artifact_paths(folder, manifest)
    cases = manifest.get("cases")
    if not isinstance(cases, list) or not cases:
        raise LabError("artifact_corrupt", "study manifest has no cases")
    manifests: list[Path] = []
    case_ids: set[str] = set()
    case_axes: set[tuple[str, str, str]] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise LabError("artifact_corrupt", "study case is not an object")
        case_id = case.get("id")
        refs = case.get("artifacts")
        if (
            not isinstance(case_id, str)
            or re.fullmatch(r"[0-9a-f]{64}", case_id) is None
            or case_id in case_ids
            or not isinstance(refs, list)
            or len(refs) != 3
            or any(not isinstance(ref, str) or ref not in artifacts for ref in refs)
        ):
            raise LabError("artifact_corrupt", "study case identity/artifact refs differ")
        axis_values = (
            case.get("candidate_id"),
            case.get("scenario_id"),
            case.get("sample_id"),
        )
        if not all(isinstance(value, str) and value for value in axis_values):
            raise LabError("artifact_corrupt", "study case axes are missing")
        axes = (
            str(axis_values[0]),
            str(axis_values[1]),
            str(axis_values[2]),
        )
        if axes in case_axes:
            raise LabError("artifact_corrupt", "study case axes differ")
        case_ids.add(case_id)
        case_axes.add(axes)
        matches = [
            artifacts[ref]
            for ref in refs
            if artifacts[ref].name.endswith(".csv.manifest.json")
        ]
        if len(matches) != 1:
            raise LabError("artifact_corrupt", "study case lacks one run manifest")
        manifests.append(matches[0])
    return manifests


def _validate_case_manifest(path: Path, prepared: PreparedStudy) -> None:
    value = backend.decode(path.read_bytes(), 1 << 20)
    required = {
        "manifest_schema": "prototype-run-1",
        "csv_schema": "prototype-session-journal-1",
        "execution_status": "completed",
        "recording_status": "complete",
        "scientific_validation": "unvalidated",
        "scientific_acceptance": "EXCLUDED",
    }
    for key, expected in required.items():
        if value.get(key) != expected:
            raise LabError("artifact_corrupt", f"study case manifest {key}")
    csv_path = _contained(path.parent, value.get("csv_file"))
    if (
        sha256(csv_path) != value.get("csv_sha256")
        or csv_path.stat().st_size != value.get("csv_bytes")
    ):
        raise LabError("artifact_corrupt", "study case CSV identity differs")
    steps = value.get("accepted_steps")
    if not isinstance(steps, list) or value.get("csv_rows") != len(steps) + 1:
        raise LabError("artifact_corrupt", "study case accepted-step count differs")
    if value.get("prototype_definition_sha256") != prepared.definition_sha256:
        raise LabError("artifact_corrupt", "study case definition identity differs")


def validate_output(
    scenario: PrototypeStudyScenario,
    prepared: PreparedStudy,
    folder: Path,
    replay_exits: list[int],
) -> JsonObject:
    if not replay_exits or any(code != 0 for code in replay_exits):
        raise LabError("replay_mismatch", f"native study replay exits differ: {replay_exits}")
    study_folder = folder / "study"
    manifest_path = study_folder / "study.manifest.json"
    manifest = backend.decode(manifest_path.read_bytes(), 1 << 20)
    if (
        manifest.get("schema") != "prototype-report-manifest-1"
        or re.fullmatch(r"[0-9a-f]{64}", str(manifest.get("study_id", ""))) is None
        or not isinstance(manifest.get("status"), dict)
        or manifest["status"].get("engineering") != "complete"
        or manifest["status"].get("scientific") != "EXCLUDED"
        or manifest.get("seed") != backend.decode(prepared.study.read_bytes()).get("seed")
    ):
        raise LabError("artifact_corrupt", "study manifest status/identity differs")
    manifests = case_manifests(study_folder, manifest)
    authorized = {
        path.resolve()
        for path in _artifact_paths(study_folder, manifest).values()
    }
    authorized.add(manifest_path.resolve())
    if any(path.is_symlink() for path in study_folder.rglob("*")):
        raise LabError("path_forbidden", "study output contains a symlink")
    actual = {
        path.resolve()
        for path in study_folder.rglob("*")
        if path.is_file()
    }
    if actual != authorized:
        raise LabError("artifact_corrupt", "study output contains unauthorized files")
    for path in manifests:
        _validate_case_manifest(path, prepared)
    if len(replay_exits) != len(manifests):
        raise LabError("replay_mismatch", "study replay count differs from case count")
    index_path = study_folder / "study-index.csv"
    rows = list(csv.DictReader(io.StringIO(index_path.read_text(encoding="utf-8"))))
    expected_fields = [
        "case_index",
        "case_id",
        "prototype_config",
        "prototype_csv",
        "prototype_manifest",
    ]
    cases = manifest["cases"]
    if not isinstance(cases, list):
        raise LabError("artifact_corrupt", "study cases are not an array")
    case_ids = {
        case["id"]
        for case in cases
        if isinstance(case, dict) and isinstance(case.get("id"), str)
    }
    if (
        not rows
        or list(rows[0]) != expected_fields
        or {row["case_id"] for row in rows} != case_ids
        or len(rows) != len(case_ids)
    ):
        raise LabError("artifact_corrupt", "study index rows differ from study cases")
    artifacts = _artifact_paths(study_folder, manifest)
    rows_by_case = {row["case_id"]: row for row in rows}
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("artifacts"), list):
            raise LabError("artifact_corrupt", "study case artifact refs differ")
        expected_paths = {
            artifacts[ref].relative_to(study_folder).as_posix()
            for ref in case["artifacts"]
            if isinstance(ref, str) and ref in artifacts
        }
        row = rows_by_case[case["id"]]
        actual_paths = {
            row["prototype_config"],
            row["prototype_csv"],
            row["prototype_manifest"],
        }
        if expected_paths != actual_paths:
            raise LabError("artifact_corrupt", "study index artifact paths differ")
    for row in rows:
        for field in ("prototype_config", "prototype_csv", "prototype_manifest"):
            _contained(study_folder, row[field])
    return {
        "scenarioHash": hashlib.sha256(scenario.canonical).hexdigest(),
        "studyConfigSha256": prepared.study_sha256,
        "studyManifestSha256": sha256(manifest_path),
        "studyIndexSha256": sha256(index_path),
        "caseCount": len(manifests),
        "replayExitCodes": replay_exits,
        "scientificStatus": "unvalidated",
        "scientificAcceptance": "EXCLUDED",
    }
