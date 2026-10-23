"""Strict model envelopes; dynamic challenges explicitly select frozen d1/d2."""
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from .contracts import Document, canonical, decode, parse
from .errors import LabError
from .json_types import JsonObject
from .schema_build import COUNT, UUID, array, obj
from .sources import SourceCatalog


def output_schema(stage: str, quota: int) -> JsonObject:
    if type(quota) is not int or not 1 <= quota <= 20:
        raise LabError('config_invalid', 'role quota must be 1..20')
    root = Path(__file__).parent / 'schemas'
    if stage == 'propose':
        scenario = json.loads((root / 'scenario-1.json').read_bytes())
        nested = {k: v for k, v in scenario.items() if k not in {'$schema', '$id', '$defs'}}
        schema = obj({'schemaVersion': {'const': 'proposal-1'}, 'campaignId': UUID,
                      'batchNo': COUNT, 'role': {'const': 'A'},
                      'scenarios': array(nested, minItems=1, maxItems=quota)})
        return schema | {'$defs': scenario['$defs']}
    kind = {'challenge': 'challenge-1', 'assessment': 'assessment-1'}.get(stage)
    if kind is None:
        raise LabError('config_invalid', 'unsupported model stage; audit is disabled')
    schema = json.loads((root / f'{kind}.json').read_bytes())
    if stage == 'challenge':
        schema['properties']['challenges']['maxItems'] = quota
        schema['properties']['challenges']['minItems'] = 1
    return schema


def parse_output(raw: bytes, *, campaign_id: str, batch_no: int, role: str, stage: str,
                 quota: int, bundle_hash: str | None = None, catalog: SourceCatalog | None = None) -> Document:
    if len(raw) > 1048576:
        raise LabError('resource_exhausted', 'model response exceeds 1 MiB')
    data = decode(raw, max_bytes=1048576)
    schema = output_schema(stage, quota)
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data))
    if errors:
        raise LabError('schema_invalid', errors[0].message)
    if data['campaignId'] != campaign_id or data['batchNo'] != batch_no or data['role'] != role:
        raise LabError('schema_invalid', 'model response context mismatch')
    if stage == 'propose':
        for item in data['scenarios']:
            if item['campaignId'] != campaign_id:
                raise LabError('schema_invalid', 'nested scenario campaign mismatch')
            parse(canonical(item), 'scenario-1', catalog=catalog)
    else:
        parse(raw, data['schemaVersion'], catalog=catalog, max_bytes=1048576)
    if stage == 'assessment' and (bundle_hash is None or data['inputBundleHash'] != bundle_hash):
        raise LabError('schema_invalid', 'assessment bundle mismatch')
    return Document(data['schemaVersion'], canonical(data), hashlib.sha256(raw).hexdigest(), catalog.sha256 if catalog else None)
