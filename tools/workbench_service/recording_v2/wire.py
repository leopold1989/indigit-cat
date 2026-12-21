"""Closed v2 byte boundary; stdlib follows the existing project contract reader."""
from __future__ import annotations
from collections.abc import Iterable
from dataclasses import dataclass
import hashlib
import json
import math
import stat
from typing import Final
from typing import assert_never
from pathlib import Path

type Json = None | bool | int | float | str | list[Json] | dict[str, Json]
FRAME: Final = 1048576
PAGE: Final = 65536
SUPPLEMENT: Final = 16777216


def storage_bytes(root: Path, public_store: Path | None = None) -> int:
    """Charge the whole shared public DB conservatively, including WAL/SHM."""
    used = 0
    for path in root.rglob('*'):
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode):
            used += info.st_size
    if public_store is not None:
        for path in (public_store, Path(str(public_store) + '-wal'), Path(str(public_store) + '-shm')):
            try:
                used += path.stat().st_size
            except FileNotFoundError:
                continue
    return used


class Rejected(ValueError):
    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def encode(value: Json) -> bytes:
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')


def pairs(items: list[tuple[str, Json]]) -> dict[str, Json]:  # noqa: DICT_OK — JSON boundary
    result: dict[str, Json] = {}
    for key, value in items:
        if key in result:
            raise Rejected('duplicate:' + key)
        result[key] = value
    return result


def finite(value: Json, depth: int = 0) -> None:
    if depth > 64:
        raise Rejected('depth')
    if type(value) is float and not math.isfinite(value):
        raise Rejected('finite')
    if isinstance(value, str):
        try:
            value.encode('utf-8')
        except UnicodeError as error:
            raise Rejected('unicode') from error
    if isinstance(value, dict):
        for key, child in value.items():
            finite(key, depth + 1)
            finite(child, depth + 1)
    if isinstance(value, list):
        for child in value:
            finite(child, depth + 1)


def _plainly_finite(value: Json) -> bool:
    """Prove finite()'s acceptance in C; False only defers to finite() for the exact error."""
    stack = [(value, 0)]
    while stack:
        node, depth = stack.pop()
        children = node.values() if type(node) is dict else node if type(node) is list else None
        if not children:
            continue
        if depth >= 64:
            return False
        stack.extend((child, depth + 1) for child in children if type(child) is dict or type(child) is list)
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False, check_circular=False).encode('utf-8')
    except ValueError:
        return False
    return True


def decode(raw: bytes) -> Json:
    if not raw or len(raw) > SUPPLEMENT or raw.startswith(b'\xef\xbb\xbf'):
        raise Rejected('json-size-or-bom')
    try:
        value: Json = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                                 parse_int=lambda token: -0.0 if token == '-0' else int(token))
    except (UnicodeError, ValueError, RecursionError) as error:
        raise Rejected('json') from error
    if not _plainly_finite(value):
        finite(value)
    return value


def closed(value: Json, keys: str) -> dict[str, Json]:  # noqa: DICT_OK — JSON boundary
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise Rejected('closed:' + keys)
    return value


def integer(value: Json) -> int:
    if type(value) is not int or not 0 <= value <= 9007199254740991:
        raise Rejected('uint')
    return value


def number(value: Json) -> int | float:
    if type(value) not in (int, float):
        raise Rejected('number')
    try:
        if not math.isfinite(value):
            raise Rejected('number')
    except OverflowError as error:
        raise Rejected('number') from error
    return value


def text(value: Json) -> str:
    if not isinstance(value, str):
        raise Rejected('text')
    return value


def array(value: Json) -> list[Json]:
    if not isinstance(value, list):
        raise Rejected('array')
    return value


@dataclass(frozen=True, slots=True)
class Scope:
    session: str
    generation: int
    batch: int
    accepted: int
    payload_hash: str


@dataclass(frozen=True, slots=True)
class ManifestScope:
    session: str
    generation: int
    accepted: int
    side: str
    csv_hash: str
    csv_bytes: int


def reassemble(raw_pages: Iterable[bytes], scope: Scope | ManifestScope) -> bytes:
    match scope:
        case Scope():
            keys = 'format batchSequence payloadSha256 supplementSha256 offset nextOffset totalBytes dataHex'
            kind, version, hash_key = 'recording', 'qt-csv-supplement-2', 'supplementSha256'
        case ManifestScope():
            keys = 'format sideId csvSha256 csvBytes manifestSha256 offset nextOffset totalBytes dataHex'
            kind, version, hash_key = 'manifest', 'qt-csv-manifest-1', 'manifestSha256'
        case unreachable:
            assert_never(unreachable)
    chunks: list[bytes] = []
    offset, total, expected_hash, finished = 0, None, None, False
    for count, raw in enumerate(raw_pages, 1):
        if count > SUPPLEMENT // PAGE or len(raw) > FRAME or finished:
            raise Rejected('page-bound')
        page = closed(decode(raw), 'protocol sessionId seq kind status generation acceptedStep pendingSamples durable scientificStatus ' + keys)
        if (page['protocol'] != 'workbench-worker-v2' or page['kind'] != kind
                or page['format'] != version or page['sessionId'] != scope.session
                or integer(page['generation']) != scope.generation
                or integer(page['acceptedStep']) != scope.accepted
                or page['durable'] is not False or page['scientificStatus'] != 'unvalidated'):
            raise Rejected('page-scope')
        if page['status'] not in (('ready', 'paused', 'completed') if kind == 'manifest' else ('ready', 'running', 'paused', 'completed')):
            raise Rejected('page-state')
        match scope:
            case Scope():
                if integer(page['batchSequence']) != scope.batch or page['payloadSha256'] != scope.payload_hash or not 1 <= integer(page['pendingSamples']) <= 128:
                    raise Rejected('recording-page-binding')
            case ManifestScope():
                if page['sideId'] != scope.side or page['csvSha256'] != scope.csv_hash or integer(page['csvBytes']) != scope.csv_bytes or integer(page['pendingSamples']) != 0:
                    raise Rejected('manifest-page-binding')
            case unreachable:
                assert_never(unreachable)
        integer(page['seq'])
        size, sha = integer(page['totalBytes']), text(page[hash_key])
        if not 0 < size <= SUPPLEMENT or (total is not None and total != size) or (expected_hash is not None and expected_hash != sha):
            raise Rejected('page-identity')
        total, expected_hash = size, sha
        if integer(page['offset']) != offset:
            raise Rejected('page-offset')
        try:
            encoded_hex = text(page['dataHex'])
            chunk = bytes.fromhex(encoded_hex)
        except ValueError as error:
            raise Rejected('page-hex') from error
        if encoded_hex != chunk.hex() or len(chunk) != min(PAGE, size - offset) or not chunk:
            raise Rejected('page-size')
        offset += len(chunk)
        finished = page['nextOffset'] is None
        if (finished and offset != size) or (not finished and integer(page['nextOffset']) != offset):
            raise Rejected('page-truncated')
        chunks.append(chunk)
    result = b''.join(chunks)
    if not finished or len(result) != total or digest(result) != expected_hash:
        raise Rejected('page-hash-or-terminal')
    return result
