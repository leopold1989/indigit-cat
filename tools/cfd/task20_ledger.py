"""Read-only continuous WAL verification; never instantiate another writer."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import time

from tools.cfd.contracts import ContractError, Record, closed, digest, locked_open, safe_relative, strict_json
from tools.cfd.task20_protocol import Deadline, Owner


def inspect_journal(root: Path, owner: Owner, deadline: Deadline, limit: int, reserve: int) -> Record:
    """Return actual byte/history evidence, not recovery or completion authority."""
    paths, identifiers, pending = {}, {}, {}
    positive, journal_bytes, sequence = 0, 0, 0
    cutoffs = {}
    with locked_open(root / 'journal.jsonl') as stream:
        if os.fstat(stream.fileno()).st_size > limit:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original journal exceeds frozen partition')
        header_raw = stream.readline(1048577)
        header = closed(strict_json(header_raw), 'seq previousRecordHash runId generation writerNonce limit_bytes diagnosticReserve_bytes backend')
        if (not header_raw.endswith(b'\n')
                or any(type(header[k]) is not int for k in ('seq', 'generation', 'limit_bytes', 'diagnosticReserve_bytes'))
                or header['seq'] != 0 or header['previousRecordHash'] != '0' * 64
                or (header['runId'], header['generation'], header['writerNonce'], header['limit_bytes'],
                    header['diagnosticReserve_bytes'], header['backend']) !=
                (owner.run_id, owner.generation, owner.nonce, limit, reserve, 'software_logical_byte_ledger')):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original journal bootstrap differs')
        previous, journal_bytes = digest(header_raw), len(header_raw)
        cutoffs[0] = previous
        while raw := stream.readline(1048577):
            deadline.remaining(time.monotonic())
            if len(raw) > 1048576 or not raw.endswith(b'\n'):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Truncated or oversized original journal row')
            row = closed(strict_json(raw), 'seq previousRecordHash runId generation writerNonce opId kind rootId targetFileId precharge_bytes journalPrecharge_bytes logicalBefore_bytes logicalAfter_bytes outcome reason')
            sequence += 1
            if (type(row['seq']) is not int or type(row['generation']) is not int
                    or (row['seq'], row['previousRecordHash'], row['runId'], row['generation'], row['writerNonce']) != (
                        sequence, previous, owner.run_id, owner.generation, owner.nonce)):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original journal continuity/owner mismatch')
            for key in ('precharge_bytes', 'journalPrecharge_bytes', 'logicalBefore_bytes'):
                if type(row[key]) is not int or row[key] < 0:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Invalid original journal amount')
            relative = row['targetFileId'].rsplit('@', 1)[0]
            safe_relative(relative)
            match row['outcome']:
                case 'reserved':
                    if row['opId'] in pending:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original operation reservation replay')
                    pending[row['opId']] = (row, len(raw))
                    if row['reason'] == 'diagnostic_reservation':
                        reserve = max(0, reserve - row['precharge_bytes'] - row['journalPrecharge_bytes'])
                case 'committed':
                    pair = pending.pop(row['opId'], None)
                    if pair is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Commit has no original reservation')
                    original, reservation_length = pair
                    if (any(row[k] != original[k] for k in ('kind', 'rootId', 'logicalBefore_bytes', 'precharge_bytes', 'journalPrecharge_bytes'))
                            or original['targetFileId'].rsplit('@', 1)[0] != relative
                            or type(row['logicalAfter_bytes']) is not int
                            or not original['logicalBefore_bytes'] <= row['logicalAfter_bytes'] <= original['logicalBefore_bytes'] + original['precharge_bytes']
                            or reservation_length + len(raw) > original['journalPrecharge_bytes']):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original committed amount/identity exceeds reservation')
                    if relative in paths and original['logicalBefore_bytes'] != paths[relative][0]:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original logical prefix was reset')
                    device, inode = row['targetFileId'].rsplit('@', 1)[1].split(':')
                    identifiers[relative] = (int(device), int(inode))
                    paths[relative] = (row['logicalAfter_bytes'], row['reason'])
                    positive += row['logicalAfter_bytes'] - original['logicalBefore_bytes']
                case _:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown original journal outcome')
            previous, journal_bytes = digest(raw), journal_bytes + len(raw)
            cutoffs[sequence] = previous
    publications = 'control/publications.jsonl'
    if publications in paths:
        operations = {}
        with locked_open(root / publications) as stream:
            while raw := stream.readline(1048577):
                deadline.remaining(time.monotonic())
                if len(raw) > 1048576 or not raw.endswith(b'\n'):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Truncated/oversized publication row')
                event = closed(strict_json(raw), 'opId outcome source target')
                safe_relative(event['source']); safe_relative(event['target'])
                if event['outcome'] == 'intent' and event['opId'] not in operations:
                    operations[event['opId']] = event
                elif event['outcome'] == 'committed':
                    initial = operations.pop(event['opId'], None)
                    if initial is None or any(initial[k] != event[k] for k in ('source', 'target')):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Publication commit changed original intent')
                    for old in list(paths):
                        if old == event['source'] or old.startswith(event['source'] + '/'):
                            new = event['target'] + old[len(event['source']):]
                            if new in paths:
                                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Publication path collision')
                            paths[new], identifiers[new] = paths.pop(old), identifiers.pop(old)
                else:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Publication intent replay/unknown outcome')
        if operations:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unresolved publication retains occupancy')
    retained_claim = root / 'service-control/active.claim'
    service_names = {'service-control/active.claim': retained_claim if retained_claim.is_file() else root.parent / 'active.claim',
                     'service-control/' + owner.run_id + '.seal.json': root.parent / (owner.run_id + '.seal.json')}
    for relative, (length, expected_hash) in paths.items():
        deadline.remaining(time.monotonic())
        path = service_names.get(relative, root.joinpath(*safe_relative(relative)))
        with locked_open(path) as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != length or (info.st_dev, info.st_ino) != identifiers[relative]:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original committed inode/type/link changed')
            count, hasher = 0, hashlib.sha256()
            while chunk := stream.read(32768):
                deadline.remaining(time.monotonic())
                hasher.update(chunk); count += len(chunk)
                if count > length:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original file grew beyond its charge')
            after = os.fstat(stream.fileno())
            if (count, hasher.hexdigest()) != (length, expected_hash) or (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
                    after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
                raise ContractError('HashMismatch', '', 'Original charged bytes changed')
    actual = set()
    for path in root.rglob('*'):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ContractError('UnsafePath', '', 'Readonly ledger found alias/special inode')
        actual.add(path.relative_to(root).as_posix())
    external_names = {name for name, path in service_names.items() if not path.is_relative_to(root)}
    expected = (set(paths) - external_names) | {'journal.jsonl'}
    if actual != expected:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Readonly ledger found omitted/unmetered payload')
    pending_bytes = sum(row['precharge_bytes'] + row['journalPrecharge_bytes'] for row, _ in pending.values())
    committed = journal_bytes + sum(value[0] for value in paths.values())
    if committed + pending_bytes + reserve > limit:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original ledger exceeds frozen partition')
    return {'ledgerSeq': sequence, 'ledgerHash': previous, 'journalBytes': journal_bytes,
        'logicalLive_bytes': committed, 'positiveGrowth_bytes': positive + journal_bytes,
        'pending_bytes': pending_bytes, 'unusedDiagnosticReserve_bytes': reserve,
        'cutoffs': {str(key): value for key, value in cutoffs.items()},
        'paths': {key: {'bytes': v[0], 'sha256': v[1]} for key, v in paths.items()},
        'fileIds': {key: list(value) for key, value in identifiers.items()}}
