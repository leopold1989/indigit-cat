import hashlib
from pathlib import Path

from .errors import ErrorCode, StudyError
from .execution_evidence import CaseEvidence, ExecutionEvidence, load_evidence
from .json_input import object_at, parse_json
from .metrics import summarize
from .process import measured_bytes
from .record_io import MAX_MANIFEST_BYTES, artifact, artifact_bytes, encoded_index, local_path, publish
from .record_types import CaseRecord, RecordStatus, StudyIndex
from .records import _native_from_bytes
from .schema import StudyCase


def _case(root: Path, evidence: ExecutionEvidence, plan_case: StudyCase, execution: CaseEvidence) -> CaseRecord:
    csv_info, manifest_info, recording = None, None, None
    status, reason = RecordStatus.INVALID, ""
    hashes = False
    try:
        csv_info, csv_data = artifact_bytes(root, execution.csv, evidence.plan.limits.max_csv_bytes)
        manifest_info, manifest_data = artifact_bytes(root, execution.manifest, MAX_MANIFEST_BYTES)
        manifest = object_at(parse_json(manifest_data, max_bytes=MAX_MANIFEST_BYTES, allow_empty_strings=True),
                             execution.manifest)
        hashes = manifest.get("csv_sha256") == csv_info.sha256 and manifest.get("csv_bytes") == csv_info.size_bytes
        recording = _native_from_bytes(evidence.plan, plan_case, execution.csv, execution.manifest,
                                       csv_info, csv_data, manifest_info, manifest_data)
        del csv_data, manifest_data
        complete = not recording.partial and execution.status == "completed"
        status = RecordStatus.COMPLETE if complete else RecordStatus.PARTIAL
        reason = "" if complete else execution.reason or "native accepted prefix or incomplete execution"
        if (artifact(root, execution.csv, evidence.plan.limits.max_csv_bytes) != csv_info or
                artifact(root, execution.manifest, MAX_MANIFEST_BYTES) != manifest_info):
            raise StudyError(ErrorCode.INPUT, execution.csv, "record bytes changed during inspection")
    except FileNotFoundError as error:
        status = RecordStatus.PARTIAL if csv_info is not None else RecordStatus.MISSING
        reason = str(error)
    except (StudyError, UnicodeError, OSError) as error:
        status, reason, recording = RecordStatus.INVALID, str(error), None
    return CaseRecord(plan_case.case_id, plan_case.candidate_id, plan_case.scenario_id,
                      plan_case.contract.model_version, plan_case.contract.csv_schema, execution.status.value,
                      status, reason, csv_info, manifest_info, len(recording.rows) if recording else 0,
                      recording.rows[-1][0] if recording else None, hashes, recording is not None,
                      summarize(evidence.plan, plan_case, recording, status == RecordStatus.COMPLETE, csv_info))


def inspect_study(root: Path) -> StudyIndex:
    """Read local relative evidence afresh; archived source/build/solver paths are never dereferenced."""
    root = root.resolve()
    evidence = load_evidence(root)
    size, violation = measured_bytes(root, evidence.plan.limits.max_csv_bytes)
    if violation or size > evidence.plan.limits.max_disk_bytes:
        raise StudyError(ErrorCode.BUDGET, str(root), violation or "study disk budget exceeded")
    cases = tuple(_case(root, evidence, case, execution)
                  for case, execution in zip(evidence.plan.cases, evidence.cases, strict=True))
    for file in (evidence.definition_file, evidence.plan_file, evidence.execution_file, evidence.build_file, evidence.start_file):
        if artifact(root, file.path, 16777216) != file:
            raise StudyError(ErrorCode.INPUT, file.path, "metadata bytes changed during inspection")
    return StudyIndex("longitudinal-design-index-1", evidence.definition.study_identity, evidence.plan.model.value,
                      evidence.plan.powertrain.value, evidence.status == "completed" and
                      all(case.status == RecordStatus.COMPLETE for case in cases),
                      evidence.definition_file, evidence.plan_file, evidence.execution_file, evidence.build_file,
                      evidence.start_file, evidence.status.value, cases)


def seal_index(root: Path, index: StudyIndex) -> Path:
    current = inspect_study(root)
    if current != index:
        raise StudyError(ErrorCode.INPUT, str(root), "index is stale; evidence changed")
    data = encoded_index(index)
    directory = local_path(root, "indexes")
    directory.mkdir(exist_ok=True)
    output = local_path(root, "indexes/" + hashlib.sha256(data).hexdigest() + ".json")
    size, violation = measured_bytes(root, 67108864)
    limits = load_evidence(root).plan.limits
    if output.exists():
        if output.stat().st_size != len(data) or output.read_bytes() != data:
            raise StudyError(ErrorCode.INPUT, str(output), "existing immutable index differs")
        return output
    if violation or size + len(data) > limits.max_disk_bytes:
        raise StudyError(ErrorCode.BUDGET, str(output), "index publication exceeds study disk budget")
    publish(output, data)
    return output
