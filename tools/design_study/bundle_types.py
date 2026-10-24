from dataclasses import dataclass
from enum import StrEnum

from .record_types import Artifact


class RightsBasis(StrEnum):
    ORIGINAL_CONTENT = "original_content"
    EXPLICIT_PERMISSION = "explicit_permission"


@dataclass(frozen=True, slots=True)
class Permission:
    redistribution: str
    basis: RightsBasis
    authority: str
    terms: str


@dataclass(frozen=True, slots=True)
class LicensedArtifact:
    artifact: Artifact
    permission: Permission


@dataclass(frozen=True, slots=True)
class BundleRights:
    study_identity: str
    operator: str
    metadata_rights: Permission
    artifacts: tuple[LicensedArtifact, ...]


@dataclass(frozen=True, slots=True)
class ReplayAccounting:
    consumed: int
    remaining: int
    lock_present: bool


@dataclass(frozen=True, slots=True)
class BundleManifest:
    schema: str
    study_identity: str
    index_sha256: str
    solver_sha256: str
    files: tuple[Artifact, ...]
    directories: tuple[str, ...]
    rights_sha256: str
    replay_consumed: int
    replay_remaining: int
    replay_lock_present: bool


@dataclass(frozen=True, slots=True)
class BundleVerification:
    schema: str
    status: str
    study_identity: str
    bundle_manifest_sha256: str
    file_count: int
    total_bytes: int
    replay_consumed: int
    replay_remaining: int
    replay_interrupted: bool
    rights_status: str = "operator_declared_not_independently_verified"
    scientific_validation: str = "unvalidated"
    numerical_reproduction: str = "not_checked"
