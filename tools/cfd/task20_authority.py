"""Protected local maintainer registry; supplied job approval is only data."""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat
import sys
from typing import Final

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, read_artifact, strict_json

REGISTRY: Final = Path('/etc/vehicle-cfd/runtime-policy.json')
REQUIRED_ROLES: Final = frozenset(('installed_adapter_evidence', 'native_storage_proof',
                                  'windows_writer_proof', 'publication_capability_proof', 'runtime_configuration'))
@dataclass(frozen=True, slots=True)
class _ReaderOrigin:
    pass


_READER_ORIGIN: Final = _ReaderOrigin()


@dataclass(frozen=True, slots=True)
class ReaderAuthority:
    """An in-process protected-reader result, never a decoded job/bridge record."""
    raw: bytes
    origin: _ReaderOrigin


def require_reader_authority(authority: ReaderAuthority) -> Record:
    if not isinstance(authority, ReaderAuthority) or authority.origin is not _READER_ORIGIN:
        raise ContractError('RuntimeBlocked', '/runtime/authority', 'Full authority requires a protected-reader result')
    return strict_json(authority.raw)


def protected_bytes(path: Path) -> bytes:
    """Pin every ancestor and the same file FD; reject all extended ACLs."""
    if sys.platform != 'linux' or not path.is_absolute() or '..' in path.parts:
        raise ContractError('RuntimeBlocked', '/runtime/authority', 'Protected registry requires Linux absolute root-owned path')
    with ExitStack() as handles:
        parent = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        handles.callback(os.close, parent)
        for index, component in enumerate(path.parts[1:]):
            directory = index < len(path.parts) - 2
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_DIRECTORY if directory else 0)
            fd = os.open(component, flags, dir_fd=parent)
            handles.callback(os.close, fd)
            info = os.fstat(fd)
            if (info.st_uid != 0 or info.st_mode & 0o022
                    or (directory and not stat.S_ISDIR(info.st_mode))
                    or (not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1))
                    or any(name.startswith('system.posix_acl_') for name in os.listxattr(fd))):
                raise ContractError('RuntimeBlocked', '/runtime/authority', 'Registry ownership, type, mode or ACL is unsafe')
            parent = fd
        before = os.fstat(parent)
        if before.st_size > 1048576:
            raise ContractError('RuntimeBlocked', '/runtime/authority', 'Registry exceeds parser bound')
        raw = b''
        while len(raw) <= 1048576:
            chunk = os.read(parent, min(65536, 1048577 - len(raw)))
            if not chunk:
                break
            raw += chunk
        after = os.fstat(parent)
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                or len(raw) != before.st_size):
            raise ContractError('OwnershipOrRecoveryUnknown', '/runtime/authority', 'Registry changed during same-handle read')
        return raw


def match_entry(raw: bytes, value: Record, artifacts: tuple[Record, Record]) -> Record:
    """Match exact immutable hashes and required evidence, never approval flags."""
    binding_art, approval_art = artifacts
    registry = closed(strict_json(raw), 'entries')
    entries = registry['entries']
    if not isinstance(entries, list):
        raise ContractError('InvalidType', '/entries', 'Registry entries must be an array')
    config_ids = set()
    candidates = []
    inventory = {a['id']: a for a in value['inputArtifacts'] + value['outputArtifacts']}
    for index, entry in enumerate(entries):
        closed(entry, 'configId jobId runId generation bindingSha256 approvalSha256 evidence')
        if not isinstance(entry['configId'], str) or not entry['configId'] or entry['configId'] in config_ids:
            raise ContractError('IdentityMismatch', '/entries', 'Registry configuration identities must be unique')
        config_ids.add(entry['configId'])
        if any(type(entry[k]) is not type(value[k]) or entry[k] != value[k]
               for k in ('jobId', 'runId', 'generation')):
            continue
        if entry['bindingSha256'] != binding_art['sha256'] or entry['approvalSha256'] != approval_art['sha256']:
            continue
        if not isinstance(entry['evidence'], list):
            raise ContractError('InvalidType', '/entries/evidence', 'Evidence array required')
        evidence_ids = set()
        roles = set()
        for reference in entry['evidence']:
            closed(reference, 'id sha256')
            art = inventory.get(reference['id'])
            if art is None or art['id'] in evidence_ids or art['sha256'] != reference['sha256']:
                raise ContractError('IdentityMismatch', '/entries/evidence', 'Registry evidence differs from exact job artifacts')
            roles.add(art['role'])
            evidence_ids.add(art['id'])
        if not REQUIRED_ROLES <= roles:
            raise ContractError('RuntimeBlocked', '/entries/evidence', 'Required storage/writer/publication/configuration evidence missing')
        candidates.append({'configId': entry['configId'], 'registrySha256': digest(raw), 'entryIndex': index,
                           **{k: value[k] for k in ('jobId', 'runId', 'generation')},
                           'bindingSha256': binding_art['sha256'], 'approvalSha256': approval_art['sha256'],
                           'evidence': entry['evidence']})
    if len(candidates) != 1:
        raise ContractError('RuntimeBlocked', '/runtime/authority', 'No unique protected maintainer registration for this exact run')
    return candidates[0]


def read_runtime_policy(value: Record, binding: Record, package_root: Path) -> ReaderAuthority:
    """The public native boundary has no caller-selectable registry path."""
    bindings = [a for a in value['inputArtifacts'] if a['role'] == 'service_runtime_binding']
    approvals = [a for a in value['inputArtifacts'] if a['id'] == binding['approvalRef'] and a['role'] == 'environment_authorization']
    if len(bindings) != 1 or len(approvals) != 1:
        raise ContractError('RuntimeBlocked', '/runtime/authority', 'One binding and its exact authorization artifact required')
    for art in value['inputArtifacts'] + value['outputArtifacts']:
        actual = read_artifact(package_root, art['path'])
        if actual.bytes != art['bytes'] or actual.sha256 != art['sha256']:
            raise ContractError('HashMismatch', '/runtime/authority', 'Authority input changed')
    try:
        proof=match_entry(protected_bytes(REGISTRY), value, (bindings[0], approvals[0]))
        from tools.cfd.task20_configuration import load_configuration
        config=load_configuration(value,package_root)
        if binding['storage']['root']!=config.parent+'/payload.fs' or binding['storage']['backingFile']!=config.parent+'/payload.img':
            raise ContractError('RuntimeBlocked','/runtime/storage','Only the registered root-private nested persistent image mapping is current')
        from tools.cfd.contracts import encoded
        return ReaderAuthority(encoded(proof), _READER_ORIGIN)
    except OSError as exc:
        raise ContractError('RuntimeBlocked', '/runtime/authority', 'Protected maintainer registry unavailable: ' + str(exc)) from exc


def revoke_owned_entry(raw: bytes, config_id: str, entry_sha256: str) -> bytes:
    """Prepare entry-only revocation; the authorized maintainer owns installation."""
    registry = closed(strict_json(raw), 'entries')
    entries = registry['entries']
    if not isinstance(entries, list):
        raise ContractError('InvalidType', '/entries', 'Registry entries must be an array')
    matches = [entry for entry in entries if entry.get('configId') == config_id]
    if len(matches) != 1 or digest(encoded(matches[0])) != entry_sha256:
        raise ContractError('OwnershipOrRecoveryUnknown', '/entries', 'Owned registry entry changed or is not unique')
    return encoded({'entries': [entry for entry in entries if entry.get('configId') != config_id]})
