from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from typing import Final

from .bundle_archive import validate_archive
from .bundle_replay import replay_accounting
from .bundle_types import ReplayAccounting
from .errors import ErrorCode, StudyError
from .execution_evidence import load_evidence
from .paths import bounded_bytes, checked_path, scan_tree
from .record_io import MAX_MANIFEST_BYTES, MAX_METADATA_BYTES, artifact, document, encoded_index
from .record_types import Artifact, RecordStatus
from .report_data import ReportSnapshot
from .report_render import render_report
from .report_snapshot import compose_report_snapshot

WRAPPER_FILES: Final = ("bundle.json", "bundle-rights.json", "RECONSTRUCT.txt")
BASE_FILES: Final = ("definition.json", "plan.json", "execution.json", "execution-start.json", "build-receipt.json")
INDEX_FILE: Final = re.compile(r"indexes/[0-9a-f]{64}\.json\Z")
REPLAY_RECEIPT: Final = re.compile(r"replays/receipt-[0-9a-f]{64}\.json\Z")
ATTEMPT_FILE: Final = re.compile(r"replays/attempts/[0-9]{4}/(?:attempt\.json|result\.json|stdout\.log|stderr\.log)\Z")
ATTEMPT_DIR: Final = re.compile(r"replays/attempts/[0-9]{4}(?:/scratch)?\Z")


@dataclass(frozen=True, slots=True)
class BundleInventory:
    snapshot: ReportSnapshot
    files: tuple[Artifact, ...]
    directories: tuple[str, ...]
    replay: ReplayAccounting


def inventory(study: Path) -> BundleInventory:
    root = checked_path(study)
    if not root.is_dir():
        raise StudyError(ErrorCode.INPUT, str(study), "existing local study directory required")
    snapshot = compose_report_snapshot(root)
    tree = scan_tree(root, snapshot.definition.limits.max_disk_bytes)
    wrappers = set(WRAPPER_FILES).intersection(tree.files)
    if wrappers and (wrappers != set(WRAPPER_FILES) or document(root, "bundle.json").get("schema") != "longitudinal-design-bundle-1"):
        raise StudyError(ErrorCode.SCHEMA, "bundle.json", "only a complete known prior wrapper may be excluded during repackaging")
    required = set(BASE_FILES)
    directories = {"cases", "indexes", "replays", "replays/lock", "replays/attempts"}
    for case in snapshot.records.cases:
        if case.status not in {RecordStatus.COMPLETE, RecordStatus.PARTIAL} or case.csv is None or case.manifest is None or not case.semantic_matches:
            raise StudyError(ErrorCode.MISSING, case.case_id, "bundle requires every planned native CSV and manifest; invalid/missing records cannot be omitted")
        prefix = "cases/" + case.case_id
        directories.add(prefix)
        required.update((case.csv.path, case.manifest.path, *(prefix + "/" + name for name in
                        ("stdout.log", "stderr.log", "execution.json", "intent.json"))))
    if not required.issubset(tree.files):
        raise StudyError(ErrorCode.MISSING, str(root), "required study records or logs missing")
    reports = tuple(name for name in tree.files if "/" not in name and name.endswith(".html"))
    if not 1 <= len(reports) <= 32:
        raise StudyError(ErrorCode.BUDGET, str(root), "bundle requires 1 to 32 current verified offline reports")
    for directory in tree.directories:
        if directory not in directories and ATTEMPT_DIR.fullmatch(directory) is None:
            raise StudyError(ErrorCode.INPUT, directory, "directory is outside the study bundle allowlist")
    files: list[Artifact] = []
    expected_report = render_report(snapshot)
    expected_index = encoded_index(snapshot.records)
    for name in tree.files:
        if name in WRAPPER_FILES:
            continue
        if name not in required and name not in reports and not any(pattern.fullmatch(name) for pattern in (INDEX_FILE, REPLAY_RECEIPT, ATTEMPT_FILE)):
            raise StudyError(ErrorCode.INPUT, name, "artifact is outside the study bundle allowlist; binaries/raw external data/CAD/credentials are not bundle content")
        maximum = snapshot.definition.limits.max_csv_bytes if name.endswith(".csv") else MAX_METADATA_BYTES
        if name.endswith(".manifest.json"):
            maximum = MAX_MANIFEST_BYTES
        elif name.endswith(".log"):
            maximum = 1048576
        elif name.endswith("/attempt.json"):
            maximum = 65536
        info = artifact(root, name, maximum)
        if name in reports and bounded_bytes(root / name, maximum) != expected_report:
            raise StudyError(ErrorCode.INPUT, name, "report is not the current verified snapshot rendering")
        if INDEX_FILE.fullmatch(name) and (bounded_bytes(root / name, maximum) != expected_index or Path(name).stem != info.sha256):
            raise StudyError(ErrorCode.INPUT, name, "sealed index bytes or identity differ from current records")
        if REPLAY_RECEIPT.fullmatch(name) and Path(name).stem != "receipt-" + info.sha256:
            raise StudyError(ErrorCode.INPUT, name, "immutable replay receipt filename/hash mismatch")
        files.append(info)
    validate_archive(root)
    evidence = load_evidence(root)
    replay = replay_accounting(root, evidence, snapshot.records)
    return BundleInventory(snapshot, tuple(files), tree.directories, replay)


def reconstruction(inventory: BundleInventory) -> bytes:
    data = ("Portable longitudinal design study bundle 1\n"
            "UNVALIDATED / uncalibrated research prototype. Operator rights declarations are not legal attestation.\n"
            "Wrapper format: longitudinal-design-bundle-1; Python stdlib 3.12.6 and the design_study tools are external requirements.\n"
            "No solver binary, raw external data or manufacturer CAD is included.\n"
            "Verify first: python -m tools.design_study verify --bundle BUNDLE_DIR\n"
            "Offline report: open any root .html file locally; keep the relative study tree intact.\n"
            "Optional numerical replay: python -m tools.design_study replay --study BUNDLE_DIR --solver TRUSTED_EXTERNAL_VEHICLE_CLI\n"
            "External solver SHA256: " + inventory.snapshot.provenance.solver_sha256 + "\n"
            "External runtime must match the recorded platform/toolchain/environment requirements in execution-start.json and build-receipt.json.\n"
            "Archived source/build/tool/executable paths are historical inert text; pure verify never consults them.\n"
            "Replay has side effects, consumes retained durable slots and never upgrades scientific status.\n"
            "An empty replays/lock means active/interrupted: no automatic recovery or refund.\n"
            "After replay, the static bundle manifest normally fails on new/changed files or directories. Never rewrite it in place.\n"
            "For redistribution create NEW_RIGHTS.json for the current study artifacts, then:\n"
            "python -m tools.design_study bundle --study BUNDLE_DIR --rights NEW_RIGHTS.json --output NEW_BUNDLE_DIR\n"
            "Known complete wrapper files bundle.json/bundle-rights.json/RECONSTRUCT.txt are excluded and regenerated; all ledger state remains.\n")
    return data.encode("utf-8")


def index_sha256(inventory: BundleInventory) -> str:
    return hashlib.sha256(encoded_index(inventory.snapshot.records)).hexdigest()
