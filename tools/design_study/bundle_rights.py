from pathlib import Path
from typing import Final

from .build_receipt import _hex
from .bundle_types import BundleRights, LicensedArtifact, Permission, RightsBasis
from .errors import ErrorCode, StudyError
from .json_input import JsonValue, array, enum_value, fields, read_json, text
from .paths import MAX_BUNDLE_FILES, checked_path, distinct_names, relative_name
from .record_io import MAX_METADATA_BYTES, integer
from .record_types import Artifact

PERMISSION_FIELDS: Final = ("redistribution", "basis", "authority", "terms")


def permission(raw: JsonValue, path: str) -> Permission:
    record = fields(raw, PERMISSION_FIELDS, path)
    if record["redistribution"] != "granted":
        raise StudyError(ErrorCode.INPUT, path + ".redistribution", "explicit operator redistribution grant required")
    return Permission("granted", enum_value(record["basis"], RightsBasis, path + ".basis"),
                      text(record["authority"], path + ".authority", 1024), text(record["terms"], path + ".terms", 2048))


def licensed_artifact(raw: JsonValue, path: str) -> LicensedArtifact:
    record = fields(raw, ("path", "size_bytes", "sha256", *PERMISSION_FIELDS), path)
    binding = Artifact(relative_name(text(record["path"], path + ".path", 4096)),
                       integer(record["size_bytes"], path + ".size_bytes", 2147483648),
                       _hex(text(record["sha256"], path + ".sha256"), 64, path + ".sha256"))
    grant = permission({key: record[key] for key in PERMISSION_FIELDS}, path)
    return LicensedArtifact(binding, grant)


def read_rights(path: Path) -> BundleRights:
    record = fields(read_json(checked_path(path), max_bytes=MAX_METADATA_BYTES),
                    ("schema", "study_identity", "operator", "metadata_rights", "artifacts"), "rights")
    if record["schema"] != "longitudinal-design-rights-1":
        raise StudyError(ErrorCode.SCHEMA, "rights.schema", "unsupported rights schema")
    bindings = tuple(licensed_artifact(value, f"rights.artifacts[{index}]")
                     for index, value in enumerate(array(record["artifacts"], "rights.artifacts", MAX_BUNDLE_FILES)))
    distinct_names(tuple(item.artifact.path for item in bindings))
    return BundleRights(_hex(text(record["study_identity"], "rights.study_identity"), 64, "rights.study_identity"),
                        text(record["operator"], "rights.operator", 128), permission(record["metadata_rights"], "rights.metadata_rights"), bindings)


def authorize(rights: BundleRights, identity: str, artifacts: tuple[Artifact, ...]) -> None:
    if rights.study_identity != identity or tuple(sorted((item.artifact for item in rights.artifacts), key=lambda item: item.path)) != artifacts:
        raise StudyError(ErrorCode.INPUT, "rights.artifacts", "each included source artifact needs an exact current path/byte/hash grant; no extras")
