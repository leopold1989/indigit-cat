from dataclasses import dataclass
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

from .contracts import Document, canonical
from .errors import LabError
from .files import sha256
from .guard_wire import digest, strict
from .json_types import JsonObject
from .model_contracts import output_schema, parse_output
from .schema_build import PARAMETERS
from .sources import SourceCatalog

WIRE_SCHEMA_VERSION = 'model-wire-nullable-3'
MAPPING_VERSION = 'model-wire-to-domain-2'


def omitted_constraint_paths(stage: str) -> tuple[str, ...]:
    paths = ('/$defs/Parameter/properties/sourceBasis/uniqueItems',)
    if stage in {'propose', 'challenge'}:
        collection = 'scenarios' if stage == 'propose' else 'challenges'
        paths += tuple(f'/properties/{collection}/items/properties/{key}/uniqueItems'
                       for key in ('checks', 'parentCaseIds'))
    elif stage != 'assessment':
        raise LabError('config_invalid', 'unsupported strict wire stage')
    return paths


@dataclass(frozen=True, slots=True)
class Converted:
    document: Document
    wire_sha256: str
    domain_sha256: str
    omitted_parameters: tuple[str, ...]
    omitted_templates: tuple[str, ...] = ()


def wire_schema(stage: str, quota: int) -> JsonObject:
    schema = output_schema(stage, quota)
    if stage == 'challenge':
        item = schema['properties']['challenges']['items']
        item['properties']['templateId'] = {'anyOf': [item['properties']['templateId'], {'type': 'null'}]}
        item['required'].append('templateId')
    if stage in {'propose', 'challenge'}:
        collection = 'scenarios' if stage == 'propose' else 'challenges'
        parameters = schema['properties'][collection]['items']['properties']['parameters']
        if parameters.get('required') != [] or set(parameters['properties']) != set(PARAMETERS):
            raise LabError('config_invalid', 'optional parameter schema changed; wire codec requires review')
        parameters['properties'] = {name: {'anyOf': [value, {'type': 'null'}]}
                                    for name, value in parameters['properties'].items()}
        parameters['required'] = list(parameters['properties'])
    for pointer in omitted_constraint_paths(stage):
        parent = schema
        try:
            for key in pointer.split('/')[1:-1]:
                parent = parent[key]
            if parent['uniqueItems'] is not True:
                raise KeyError('uniqueItems')
            del parent['uniqueItems']
        except (KeyError, TypeError) as error:
            raise LabError('config_invalid', 'registered wire uniqueness constraint source changed') from error
    stack = [schema]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if 'uniqueItems' in item:
                raise LabError('config_invalid', 'unregistered wire uniqueness constraint requires explicit review')
            if item.get('type') == 'object' and (set(item.get('properties', {})) != set(item.get('required', [])) or
                    item.get('additionalProperties') is not False):
                raise LabError('config_invalid', 'wire object does not meet strict required-property contract')
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return schema


def parse_wire(raw: bytes, *, campaign_id: str, batch_no: int, role: str, stage: str,
               quota: int, bundle_hash: str | None = None, catalog: SourceCatalog | None = None) -> Converted:
    data = strict(raw)
    schema = wire_schema(stage, quota)
    if next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data), None) is not None:
        raise LabError('schema_invalid', 'provider wire JSON violates the sealed strict schema')
    omitted = []
    omitted_templates = []
    if stage in {'propose', 'challenge'}:
        collection = 'scenarios' if stage == 'propose' else 'challenges'
        for index, item in enumerate(data[collection]):
            if stage == 'challenge' and item['templateId'] is None:
                del item['templateId']
                omitted_templates.append(f'/challenges/{index}/templateId')
            for name in PARAMETERS:
                if item['parameters'][name] is None:
                    del item['parameters'][name]
                    omitted.append(f'/{collection}/{index}/parameters/{name}')
    document = parse_output(canonical(data), campaign_id=campaign_id, batch_no=batch_no, role=role,
        stage=stage, quota=quota, bundle_hash=bundle_hash, catalog=catalog)
    return Converted(document, digest(raw), digest(document.canonical), tuple(sorted(omitted)), tuple(omitted_templates))


def receipt(value: Converted, stage: str, quota: int, *, call_id: str, source_binding: str) -> JsonObject:
    return {'wireSchemaVersion': WIRE_SCHEMA_VERSION, 'mappingVersion': MAPPING_VERSION,
        'callId': call_id, 'stage': stage, 'quota': quota, 'sourceBinding': source_binding,
        'mappingSourceSha256': sha256(Path(__file__)), 'wireSchemaSha256': digest(canonical(wire_schema(stage, quota))),
        'wireSchemaOmittedConstraints': [{'pointer': path, 'domainValue': True} for path in omitted_constraint_paths(stage)],
        'domainSchemaSha256': digest(canonical(output_schema(stage, quota))), 'wireOutputRawSha256': value.wire_sha256,
        'domainCanonicalSha256': value.domain_sha256, 'omittedParameters': list(value.omitted_parameters),
        'omittedTemplateSelections': list(value.omitted_templates),
        'wireSchemaArtifact': 'schema.json', 'domainSchemaArtifact': 'domain-schema.json',
        'wireOutputArtifact': 'response.txt', 'domainOutputArtifact': 'domain-response.json',
        'operation': 'declared optional whole-parameter null and challenge templateId null map to absence; dynamic requires explicit d1/d2; every other value preserved'}
