from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil

from .bundle_inventory import index_sha256, inventory, reconstruction
from .bundle_rights import authorize, read_rights
from .bundle_types import BundleManifest, BundleVerification
from .bundle_verify import verify_bundle
from .errors import ErrorCode, StudyError
from .paths import MAX_BUNDLE_FILES, MAX_TREE_ENTRIES, bounded_bytes, checked_path
from .record_io import MAX_METADATA_BYTES, artifact, publish
from .record_types import Artifact


def binding(path: str, data: bytes) -> Artifact:
    return Artifact(path, len(data), hashlib.sha256(data).hexdigest())


def copy_artifact(source: Path, destination: Path, expected: Artifact) -> None:
    digest = hashlib.sha256()
    count = 0
    with source.open("rb") as reader, destination.open("xb") as writer:
        while block := reader.read(1048576):
            count += len(block)
            if count > expected.size_bytes:
                raise StudyError(ErrorCode.INPUT, expected.path, "source grew during exclusive copy")
            digest.update(block)
            writer.write(block)
        writer.flush()
        os.fsync(writer.fileno())
    if count != expected.size_bytes or digest.hexdigest() != expected.sha256:
        raise StudyError(ErrorCode.INPUT, expected.path, "source changed during exclusive copy")


def create_bundle(study: Path, output: Path, rights_path: Path) -> BundleVerification:
    source, destination, rights_source = (checked_path(path) for path in (study, output, rights_path))
    if destination.exists():
        raise FileExistsError(str(destination))
    if not destination.parent.is_dir() or destination.is_relative_to(source) or source.is_relative_to(destination):
        raise StudyError(ErrorCode.INPUT, str(output), "exclusive output with existing parent outside source tree required")
    before = inventory(source)
    rights = read_rights(rights_source)
    authorize(rights, before.snapshot.records.study_identity, before.files)
    rights_info = artifact(rights_source.parent, rights_source.name, MAX_METADATA_BYTES)
    rights_data = bounded_bytes(rights_source, MAX_METADATA_BYTES)
    if binding(rights_source.name, rights_data) != rights_info:
        raise StudyError(ErrorCode.INPUT, str(rights_source), "rights changed while reading")
    instructions = reconstruction(before)
    files = tuple(sorted((*before.files, binding("bundle-rights.json", rights_data), binding("RECONSTRUCT.txt", instructions)), key=lambda item: item.path))
    manifest = BundleManifest("longitudinal-design-bundle-1", before.snapshot.records.study_identity, index_sha256(before),
                              before.snapshot.provenance.solver_sha256, files, before.directories,
                              hashlib.sha256(rights_data).hexdigest(), before.replay.consumed, before.replay.remaining, before.replay.lock_present)
    payload = (json.dumps(asdict(manifest), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2) + "\n").encode("utf-8")
    if (len(files) >= MAX_BUNDLE_FILES or len(files) + len(before.directories) + 1 > MAX_TREE_ENTRIES or
            len(payload) > MAX_METADATA_BYTES or sum(item.size_bytes for item in files) + len(payload) > before.snapshot.definition.limits.max_disk_bytes):
        raise StudyError(ErrorCode.BUDGET, str(output), "bundle metadata and content exceed frozen study disk budget")
    destination.mkdir()
    try:
        for name in sorted(before.directories, key=lambda name: (name.count("/"), name)):
            (destination / name).mkdir()
        for item in before.files:
            copy_artifact(source / item.path, destination / item.path, item)
        publish(destination / "bundle-rights.json", rights_data)
        publish(destination / "RECONSTRUCT.txt", instructions)
        publish(destination / "bundle.json", payload)
        if inventory(source) != before or artifact(rights_source.parent, rights_source.name, MAX_METADATA_BYTES) != rights_info:
            raise StudyError(ErrorCode.INPUT, str(source), "source or rights changed during bundle publication")
        return verify_bundle(destination)
    except (OSError, StudyError, KeyboardInterrupt):
        if checked_path(destination) != destination or destination.parent != checked_path(output).parent:
            raise StudyError(ErrorCode.INPUT, str(output), "owned cleanup target changed") from None
        shutil.rmtree(destination)
        raise
