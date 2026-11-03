"""Parse the native formatting supplement and all projected P fields before ACK."""
from __future__ import annotations
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import io
import json
import math
from pathlib import Path
import re
from typing import Final, assert_never
from .wire import Json, Rejected, Scope, array, closed, decode, digest, encode, integer, number, text
from .manifest import closed_manifest
from .column_contract import CellKind, Column, require_native_columns

SHAPES: Final = json.loads((Path(__file__).parent / 'data/native-shapes.json').read_bytes())
COLUMNS: Final = json.loads((Path(__file__).parent / 'data/columns-by-format.json').read_bytes())
NUMERIC: Final = re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z')


@dataclass(frozen=True, slots=True)
class Side:
    side_id: str
    header: bytes
    rows: tuple[bytes, ...]
    columns: tuple[Column, ...]
    manifest: bytes
    metadata: bytes
    qt_status_supported: bool


@dataclass(frozen=True, slots=True)
class Supplement:
    raw: bytes
    scope: Scope
    first: int
    count: int
    sides: tuple[Side, ...]


def numeric_fields(value: Json, fields: list[str]) -> None:
    obj = closed(value, ' '.join(fields))
    for child in obj.values():
        number(child)


def sample(value: Json, scope: Scope, step: int) -> dict[str, Json]:  # noqa: DICT_OK — JSON boundary
    item = closed(value, 'generation acceptedStep status model modelVersion integrator units coordinates scientificStatus durable sides')
    if integer(item['generation']) != scope.generation or integer(item['acceptedStep']) != step:
        raise Rejected('sample-prefix')
    if (item['durable'] is not False or item['scientificStatus'] != 'unvalidated' or item['units'] != 'SI'
            or item['coordinates'] != SHAPES['coordinates'] or item['status'] not in ('ready', 'running', 'paused', 'completed', 'failed', 'cancelled')):
        raise Rejected('sample-identity')
    for side in array(item['sides']):
        s = closed(side, 'id powertrain motion extended quantities spatial display')
        if s['id'] not in ('A', 'B') or s['powertrain'] not in ('electric', 'combustion'):
            raise Rejected('native-side-domain')
        numeric_fields(s['motion'], SHAPES['motion'])
        numeric_fields(s['display'], ['speedKmh', 'shaftSpeedRpm'])
        spatial = closed(s['spatial'], 'positionM quaternionWxyz forces')
        for key, count in [('positionM', 3), ('quaternionWxyz', 4)]:
            values = array(spatial[key])
            if len(values) != count:
                raise Rejected('spatial-tuple')
            for val in values:
                number(val)
        for force in array(spatial['forces']):
            f = closed(force, 'name pointM vectorN')
            text(f['name'])
            for key in ['pointM', 'vectorN']:
                vals = array(f[key])
                if len(vals) != 3:
                    raise Rejected('force-tuple')
                for val in vals:
                    number(val)
        if item['model'] == 'legacy':
            if s['extended'] is not None:
                raise Rejected('legacy-extended')
        else:
            ext = closed(s['extended'], ' '.join(SHAPES['extended'] + SHAPES['thermal']) + ' internalSubsteps gearIndexApplicable gear shiftPhase engineThermalAndBoostSupported axles slipPowerW fuel')
            for key in SHAPES['extended'] + ['slipPowerW']:
                number(ext[key])
            integer(ext['internalSubsteps'])
            for flag in ['gearIndexApplicable', 'engineThermalAndBoostSupported']:
                if type(ext[flag]) is not bool:
                    raise Rejected('support-bool')
            for key in ['gear', 'shiftPhase'] + SHAPES['thermal']:
                available = ext['gearIndexApplicable'] if key in ['gear', 'shiftPhase'] else ext['engineThermalAndBoostSupported']
                if available:
                    number(ext[key])
                elif ext[key] is not None:
                    raise Rejected('unsupported-null')
            axles = array(ext['axles'])
            if len(axles) != 2:
                raise Rejected('axles')
            for axle in axles:
                numeric_fields(axle, SHAPES['axle'])
            if item['model'] == 'dynamic':
                fuel = closed(ext['fuel'], ' '.join(SHAPES['fuel']) + ' shaftPowerW rearPowerW generation rejectedTrials stageEvaluations fuelRateKgS')
                for key in SHAPES['fuel'] + ['shaftPowerW', 'rearPowerW', 'fuelRateKgS']:
                    number(fuel[key])
                for key in ['generation', 'rejectedTrials', 'stageEvaluations']:
                    integer(fuel[key])
                if fuel['generation'] != step:
                    raise Rejected('fuel-generation-is-not-lifecycle-generation')
            elif ext['fuel'] is not None:
                raise Rejected('demo-fuel')
        for quantity in array(s['quantities']):
            q = closed(quantity, 'name value unit frame point pointUnavailableReason meaning unavailableReason')
            if q['value'] is not None:
                number(q['value'])
            if (q['value'] is None) != bool(text(q['unavailableReason'])):
                raise Rejected('quantity-availability')
            for key in ['name', 'unit', 'frame', 'pointUnavailableReason', 'meaning']:
                text(q[key])
            if q['point'] is None:
                if not q['pointUnavailableReason']:
                    raise Rejected('point-reason')
            else:
                text(q['point'])
    return item


def cell(value: str, column: Column) -> None:
    if value == '' and (column.optional or column.kind == 'text'):
        return
    match column.kind:
        case CellKind.TEXT:
            return
        case CellKind.BOOL:
            if value not in ('0', '1'):
                raise Rejected('csv-bool')
        case CellKind.UINT:
            if not re.fullmatch(r'0|[1-9][0-9]*', value) or int(value) > 18446744073709551615:
                raise Rejected('csv-uint')
        case CellKind.NUMBER | CellKind.TIME:
            if not NUMERIC.fullmatch(value):
                raise Rejected('csv-number')
            try:
                numeric = Decimal(value)
                binary64 = float(value)
                if not numeric.is_finite() or not math.isfinite(binary64) or (numeric != 0 and binary64 == 0):
                    raise Rejected('csv-finite')
            except InvalidOperation as error:
                raise Rejected('csv-number') from error
        case unreachable:
            assert_never(unreachable)


def parse(raw: bytes, payload: bytes, scope: Scope) -> Supplement:
    value = closed(decode(raw), 'format sessionId generation batchSequence firstAcceptedStep lastAcceptedStep sampleCount payloadSha256 sides')
    first, count = integer(value['firstAcceptedStep']), integer(value['sampleCount'])
    if (value['format'] != 'qt-csv-supplement-2' or value['sessionId'] != scope.session
            or integer(value['generation']) != scope.generation or integer(value['batchSequence']) != scope.batch
            or integer(value['lastAcceptedStep']) != scope.accepted or not 1 <= count <= 128
            or first + count - 1 != scope.accepted or value['payloadSha256'] != digest(payload) or digest(payload) != scope.payload_hash):
        raise Rejected('supplement-scope')
    samples = [sample(v, scope, first + i) for i, v in enumerate(array(decode(payload)))]
    if len(samples) != count:
        raise Rejected('sample-count')
    for snapshot in samples:
        if any(snapshot[key] != samples[0][key] for key in ['model', 'modelVersion', 'integrator']):
            raise Rejected('sample-model-identity-drift')
    sides = []
    for index, entry in enumerate(array(value['sides'])):
        s = closed(entry, 'id powertrain header columns rows manifest statusMapping quantities acceptedStatuses')
        statuses = array(s['acceptedStatuses'])
        if len(statuses) != count or any(v not in ('ready', 'running', 'paused', 'completed') for v in statuses):
            raise Rejected('accepted-recording-status')
        side_id = text(s['id'])
        if side_id != ('A' if index == 0 else 'B') or index > 1:
            raise Rejected('side-order')
        columns = []
        for spec in array(s['columns']):
            c = closed(spec, 'name type optional')
            if type(c['optional']) is not bool:
                raise Rejected('column-optional')
            try:
                kind = CellKind(text(c['type']))
            except ValueError as error:
                raise Rejected('csv-column-kind') from error
            columns.append(Column(text(c['name']), kind, c['optional']))
        header, rows = text(s['header']).encode(), tuple(text(r).encode() for r in array(s['rows']))
        if not columns or len(columns) > 1024 or len({c.name for c in columns}) != len(columns) or len(rows) != count or len(header) > 1048576:
            raise Rejected('csv-shape')
        if not header.endswith(b'\n') or not header.decode().splitlines():
            raise Rejected('csv-header')
        try:
            names = next(csv.reader([header.decode().splitlines()[-1]], strict=True))
        except csv.Error as error:
            raise Rejected('csv-header-syntax') from error
        if names != [c.name for c in columns]:
            raise Rejected('csv-columns')
        manifest = closed_manifest(s['manifest'], samples[0])
        key = 'dynamic' if manifest['model'] == 'dynamic' else 'mapped' if manifest['manifest_schema'].endswith('-2') else 'legacyGrade' if manifest['model'] == 'legacy' and 'grade' in manifest['csv_schema'] else 'extendedGrade' if 'grade' in manifest['csv_schema'] else manifest['model']
        if names != COLUMNS[key]:
            raise Rejected('complete-native-column-set')
        require_native_columns(tuple(columns), text(manifest['model']), text(s['powertrain']))
        if s['statusMapping'] != 'identity':
            raise Rejected('status-mapping')
        for snapshot, row, accepted_status in zip(samples, rows, statuses, strict=True):
            native_sides = array(snapshot['sides'])
            if len(native_sides) != len(array(value['sides'])):
                raise Rejected('side-count')
            native = closed(native_sides[index], 'id powertrain motion extended quantities spatial display')
            definitions = [{k: v for k, v in closed(q, 'name value unit frame point pointUnavailableReason meaning unavailableReason').items() if k != 'value'} for q in array(native['quantities'])]
            if native['id'] != side_id or native['powertrain'] != s['powertrain'] or encode(definitions) != encode(s['quantities']):
                raise Rejected('quantity-unit-frame-point-provenance')
            if not row.endswith(b'\n') or len(row) > 65536:
                raise Rejected('csv-row-bound')
            try:
                table = list(csv.reader(io.StringIO(row.decode(), newline=''), strict=True))
            except csv.Error as error:
                raise Rejected('csv-row-syntax') from error
            if len(table) != 1 or len(table[0]) != len(columns):
                raise Rejected('csv-width')
            for token, column in zip(table[0], columns, strict=True):
                cell(token, column)
            values = dict(zip(names, table[0], strict=True))
            motion = native['motion']
            if not isinstance(motion, dict):
                raise Rejected('motion')
            observed = float(values['time_s'])
            if observed != motion['timeS'] or (observed == 0 and math.copysign(1, observed) != math.copysign(1, motion['timeS'])):
                raise Rejected('exact-native-time')
            if manifest['model'] == 'legacy':
                for token, field in zip(table[0], SHAPES['motion'][:len(columns)], strict=True):
                    observed = float(token)
                    if observed != motion[field] or (observed == 0 and math.copysign(1, observed) != math.copysign(1, motion[field])):
                        raise Rejected('exact-native-legacy-value')
            if manifest['model'] == 'dynamic':
                if values['run_status'] != accepted_status or int(values['generation']) != snapshot['acceptedStep']:
                    raise Rejected('declared-accepted-status-or-fuel-generation')
                if snapshot['status'] != accepted_status and (snapshot['status'], accepted_status) != ('paused', 'running'):
                    raise Rejected('accepted-control-status-contract')
            elif accepted_status != snapshot['status']:
                raise Rejected('demo-accepted-status')
        qt_status_supported = manifest['model'] != 'dynamic' or all(state != 'paused' for state in statuses)
        sides.append(Side(side_id, header, rows, tuple(columns), encode(manifest), encode(s['quantities']), qt_status_supported))
    if len(sides) not in (1, 2):
        raise Rejected('sides')
    return Supplement(raw, scope, first, count, tuple(sides))
