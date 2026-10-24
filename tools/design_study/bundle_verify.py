from dataclasses import fields as dataclass_fields
from pathlib import Path

from .build_receipt import _hex
from .bundle_inventory import index_sha256, inventory, reconstruction
from .bundle_rights import authorize, read_rights
from .bundle_types import BundleManifest, BundleVerification
from .errors import ErrorCode, StudyError
from .json_input import array, boolean, fields, text
from .paths import MAX_BUNDLE_FILES, MAX_TREE_ENTRIES, bounded_bytes, checked_path, distinct_names, relative_name, scan_tree
from .record_io import MAX_METADATA_BYTES, artifact, document, integer
from .record_types import Artifact


def read_manifest(root: Path) -> BundleManifest:
    raw = fields(document(root, "bundle.json"), tuple(field.name for field in dataclass_fields(BundleManifest)), "bundle")
    if raw["schema"] != "longitudinal-design-bundle-1":
        raise StudyError(ErrorCode.SCHEMA, "bundle.schema", "unsupported bundle schema")
    files: list[Artifact] = []
    for item in array(raw["files"], "bundle.files", MAX_BUNDLE_FILES):
        value = fields(item, ("path", "size_bytes", "sha256"), "bundle.files")
        files.append(Artifact(relative_name(text(value["path"], "bundle.path", 4096)),
                              integer(value["size_bytes"], "bundle.size_bytes", 2147483648),
                              _hex(text(value["sha256"], "bundle.sha256"), 64, "bundle.sha256")))
    directories = tuple(relative_name(text(value, "bundle.directory", 4096))
                        for value in array(raw["directories"], "bundle.directories", MAX_TREE_ENTRIES))
    distinct_names((*tuple(item.path for item in files), *directories, "bundle.json"))
    if files != sorted(files, key=lambda item: item.path) or directories != tuple(sorted(directories)):
        raise StudyError(ErrorCode.INPUT, "bundle", "canonical sorted inventory required")
    hashes = tuple(_hex(text(raw[key], "bundle." + key), 64, "bundle." + key)
                   for key in ("study_identity", "index_sha256", "solver_sha256", "rights_sha256"))
    return BundleManifest("longitudinal-design-bundle-1", hashes[0], hashes[1], hashes[2], tuple(files), directories,
                          hashes[3], integer(raw["replay_consumed"], "bundle.replay_consumed", 200),
                          integer(raw["replay_remaining"], "bundle.replay_remaining", 200),
                          boolean(raw["replay_lock_present"], "bundle.replay_lock_present"))


def verify_bundle(bundle: Path) -> BundleVerification:
    root = checked_path(bundle)
    manifest = read_manifest(root)
    current = inventory(root)
    tree = scan_tree(root, current.snapshot.definition.limits.max_disk_bytes)
    if tree.files != tuple(sorted((*tuple(item.path for item in manifest.files), "bundle.json"))) or tree.directories != manifest.directories:
        raise StudyError(ErrorCode.INPUT, str(bundle), "bundle tree differs from immutable manifest")
    rights = read_rights(root / "bundle-rights.json")
    authorize(rights, current.snapshot.records.study_identity, current.files)
    rights_file = artifact(root, "bundle-rights.json", MAX_METADATA_BYTES)
    instructions = artifact(root, "RECONSTRUCT.txt", MAX_METADATA_BYTES)
    expected = tuple(sorted((*current.files, rights_file, instructions), key=lambda item: item.path))
    if (manifest.files != expected or manifest.study_identity != current.snapshot.records.study_identity or
            manifest.index_sha256 != index_sha256(current) or manifest.solver_sha256 != current.snapshot.provenance.solver_sha256 or
            manifest.rights_sha256 != rights_file.sha256 or manifest.replay_consumed != current.replay.consumed or
            manifest.replay_remaining != current.replay.remaining or manifest.replay_lock_present != current.replay.lock_present or
            bounded_bytes(root / "RECONSTRUCT.txt", MAX_METADATA_BYTES) != reconstruction(current)):
        raise StudyError(ErrorCode.INPUT, "bundle.json", "content, rights, reconstruction or durable budget binding differs")
    manifest_file = artifact(root, "bundle.json", MAX_METADATA_BYTES)
    return BundleVerification("longitudinal-design-bundle-verification-1", "verified", manifest.study_identity,
                              manifest_file.sha256, len(tree.files), tree.total_bytes, manifest.replay_consumed,
                              manifest.replay_remaining, manifest.replay_lock_present)
