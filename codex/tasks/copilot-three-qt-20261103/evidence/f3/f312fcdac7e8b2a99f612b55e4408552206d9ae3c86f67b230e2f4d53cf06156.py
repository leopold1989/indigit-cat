"""Closed native manifest types, identities and frozen dynamic provenance checks."""
from __future__ import annotations
import json
from pathlib import Path
import re
from typing import Final
from typing import TYPE_CHECKING
from dataclasses import dataclass
from contextlib import closing
import sqlite3
from .wire import Json, Rejected, array, closed, decode, digest, integer, number, text
from ..contracts import ContractError, parse as public_document

if TYPE_CHECKING:
    from .ledger import Ledger

SHAPES: Final = json.loads((Path(__file__).parent / 'data/native-shapes.json').read_bytes())
CONTRACTS: Final = json.loads((Path(__file__).parent / 'data/format-identities.json').read_bytes())
DETAILS: Final = json.loads((Path(__file__).parent / 'data/identity-details.json').read_bytes())


@dataclass(frozen=True, slots=True)
class RecordedAdmission:
    model: str
    unavailable_reason: str | None

    def require(self) -> None:
        if self.unavailable_reason is not None:
            raise ContractError('UnsupportedCombination', '/domain/mappedAero', self.unavailable_reason)


def recorded_admission(ledger: Ledger, scope: tuple[str, int]) -> RecordedAdmission:
    """Use immutable public/private input and native records, never browser/job flags.

    The current registry/worker has no approved mapped-input launch bridge.
    A map's recorded stage eligibility or hash is not that missing admission.
    """
    if ledger.public_store is None:
        raise ContractError('UnsupportedCombination', '/domain', 'Trusted public domain admission is unavailable')
    with closing(sqlite3.connect(ledger.path)) as private, closing(sqlite3.connect(ledger.public_store)) as public:
        original = private.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', scope).fetchone()
        frozen = public.execute('SELECT raw FROM runs WHERE run=? AND generation=?', scope).fetchone()
        if original is None or frozen is None:
            raise ContractError('UnsupportedCombination', '/domain', 'Original prepared/recorded domain is unavailable')
        if original[0] != frozen[0]:
            raise ContractError('HashMismatch', '/domain', 'Public/private original frozen input differs')
        request = public_document(frozen[0]).data()
        identity, domain = request['identity'], request['domain']
        mapped = domain['mappedAero']
        model = None
        for batch in ledger.originals(*scope):
            if len(batch.sides) != (2 if domain['paired'] else 1):
                raise ContractError('HashMismatch', '/domain/paired', 'Recorded side domain differs from frozen input')
            for side in batch.sides:
                manifest = decode(side.manifest)
                contracts = [c for c in CONTRACTS if c['modelVersion'] == manifest['model_version']]
                if len(contracts) != 1 or any(manifest[k] != identity[v] for k,v in
                        [('model','model'),('model_version','modelVersion'),('integrator','integrator')]):
                    raise ContractError('HashMismatch', '/identity', 'Actual recorded native identity differs from frozen admission')
                contract = contracts[0]
                model = contract['model']
                mapped = mapped or contract['mapped'] or any(key.startswith('aeromap_') for key in manifest)
                mapped = mapped or any(option[0] == '--aeromap' for option in manifest['options'])
            native_row = private.execute('SELECT NB FROM batches WHERE run=? AND generation=? AND first=?',
                                         (*scope,batch.first)).fetchone()
            prepared = decode(native_row[0]).get('configuration')
            if prepared is not None:
                if not isinstance(prepared, dict) or not isinstance(prepared.get('sides'), list):
                    raise ContractError('RecordingFailed', '/domain', 'Malformed original native consumed configuration')
                if any(prepared.get(k) != identity[v] for k,v in
                       [('model','model'),('modelVersion','modelVersion'),('integrator','integrator')]):
                    raise ContractError('HashMismatch', '/identity', 'Consumed native identity differs from recorded admission')
                for native_side in prepared['sides']:
                    if not isinstance(native_side, dict) or not isinstance(native_side.get('options'), dict):
                        raise ContractError('RecordingFailed', '/domain', 'Native per-side consumed options are unavailable')
                    mapped = mapped or '--aeromap' in native_side['options']
        if model is None:
            raise ContractError('UnsupportedCombination', '/domain', 'No actual recorded native domain is available')
    reason = ('Mapped CSV export unavailable: no approved native mapped/domain admission route is registered'
              if mapped else None)
    return RecordedAdmission(model, reason)


def closed_manifest(value: Json, snapshot: dict[str, Json]) -> dict[str, Json]:  # noqa: DICT_OK — native JSON boundary
    if not isinstance(value, dict):
        raise Rejected('manifest')
    contracts = [c for c in CONTRACTS if c['modelVersion'] == snapshot['modelVersion']]
    if len(contracts) != 1:
        raise Rejected('contract')
    contract = contracts[0]
    for native, field in [('model', 'model'), ('model_version', 'modelVersion'), ('integrator', 'integrator'), ('csv_schema', 'csvSchema'), ('manifest_schema', 'manifestSchema')]:
        if value.get(native) != contract[field] or (field in snapshot and snapshot[field] != contract[field]):
            raise Rejected('manifest-identity')
    keys = list(SHAPES['dynamicManifest'] if contract['model'] == 'dynamic' else SHAPES['demoManifest'])
    if contract['mapped']:
        keys += SHAPES['mappedManifest']
        if 'aeromap_format' in value:
            keys.remove('ride_height_m')
            keys += SHAPES['stageManifest'][:-1]
            keys += [k for k in ['aeromap_q_point_body_m', 'ride_height_m'] if k in value]
    closed(value, ' '.join(keys))
    flags = {'replayable', 'fixed_vehicle_mass', 'chemical_energy_closure_supported', 'engine_thermal_boost_supported', 'gear_index_applicable', 'aeromap_stage_map_eligible'}
    unsigned = {'csv_bytes', 'csv_rows', 'solver_threads', 'dynamic_config_raw_bytes', 'dynamic_config_canonical_bytes'}
    special = {'options', 'events', 'aeromap_stage_axes', 'aeromap_q_point_body_m'}
    for key, child in value.items():
        if key in flags:
            if type(child) is not bool:
                raise Rejected('manifest-bool')
        elif key in unsigned:
            integer(child)
        elif key in {'step_s', 'ride_height_m'}:
            number(child)
        elif key not in special:
            text(child)
    for pair in array(value['options']):
        parts = array(pair)
        if len(parts) != 2 or any(not isinstance(p, str) for p in parts):
            raise Rejected('manifest-option')
    events = array(value.get('events', []))
    if len(events) > 60002:
        raise Rejected('native-audit-event-capacity')
    previous_time, previous_step = 0, 0
    for event in events:
        e = closed(event, 'sim_time_s accepted_step command')
        time, step = number(e['sim_time_s']), integer(e['accepted_step'])
        if time < previous_time or step < previous_step or e['command'] not in ('Reset', 'Start', 'Pause', 'Step'):
            raise Rejected('native-audit-event-order-or-command')
        previous_time, previous_step = time, step
    for axis in array(value.get('aeromap_stage_axes', [])):
        a = closed(axis, 'name active values')
        text(a['name'])
        if type(a['active']) is not bool:
            raise Rejected('stage-axis-bool')
        for val in array(a['values']):
            number(val)
    if 'aeromap_q_point_body_m' in value:
        vals = array(value['aeromap_q_point_body_m'])
        if len(vals) != 3:
            raise Rejected('aero-point')
        for val in vals:
            number(val)
    if value['scientific_validation'] != 'unvalidated' or value['entry_point'] != 'desktop' or value['replayable'] is not True:
        raise Rejected('manifest-authority')
    if contract['model'] == 'dynamic':
        canonical = text(value['dynamic_config_canonical']).encode('utf-8')
        config = decode(canonical)
        rate = contract['modelVersion'].endswith('direct-rate-v0.1')
        if (not isinstance(config, dict) or value['dynamic_config_schema'] != DETAILS['rateConfigSchema' if rate else 'configSchema']
                or config.get('schema') != value['dynamic_config_schema'] or config.get('configurationId') != value['configuration_id']
                or config.get('applicableIdentity') != value['applicable_identity']
                or value['applicable_identity'] != DETAILS['genericRateIdentity' if rate else 'syntheticIdentity']
                or value['backend'] != DETAILS['dynamicBackend'] or value['backend_version'] != contract['modelVersion']
                or value['integration_identity'] != DETAILS['dynamicRateIntegration' if rate else 'dynamicIntegration']
                or value['dynamic_config_canonical_format'] != DETAILS['canonicalFormat']):
            raise Rejected('mixed-dynamic-source-family')
        if (digest(canonical) != value['dynamic_config_canonical_sha256'] or len(canonical) != value['dynamic_config_canonical_bytes']
                or value['source_policy'] != 'Exploratory' or value['fixed_vehicle_mass'] is not True
                or any(value[k] is not False for k in ['chemical_energy_closure_supported', 'engine_thermal_boost_supported', 'gear_index_applicable'])
                or not re.fullmatch('[0-9a-f]{64}', text(value['dynamic_config_raw_sha256']))):
            raise Rejected('dynamic-provenance')
    return value
