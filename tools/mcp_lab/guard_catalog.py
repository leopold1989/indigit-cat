import copy
import json
import os
from pathlib import Path
from dataclasses import dataclass

from .contracts import canonical
from .current_routes import CURRENT_ROUTES, ROLES
from .errors import LabError
from .files import seal, sha256
from .guard_wire import digest, strict
from .json_types import JsonObject
from .model_isolation import fixed_cli, role_directory
from .store_types import utc

#: Registered hash of the live catalog.  A live derivation accepts only this
#: exact installed original.
SOURCE_HASH = '64847d99f0330eac73d9e3017ef44fa33e48560afcd843eaff3db5456d5a0053'

#: Registration ids of the historical 13-model catalogs.  They stay valid only
#: for verifying archived evidence; they are never accepted for a live run.
HISTORICAL_REGISTRATIONS = {
    'e4e0e85a01087070d810670da860907ffe9947ca532ba486cbb4a9d9258b5142': 'R-13a',
    '8094a10035a76704bbc6039f2b6f8c50819ab9136e6455ef16eff6333670bb3e': 'R-13b'}
REGISTRATIONS = {SOURCE_HASH: 'R-17a', **HISTORICAL_REGISTRATIONS}

#: Registration ids a live derivation may use.
LIVE_REGISTRATIONS = (SOURCE_HASH,)

SLUGS = {role: CURRENT_ROUTES[role]['slug'] for role in ROLES}

#: Model count of the live registered catalog.
CATALOG_MODEL_COUNT = 17

#: Model count of the archived catalogs.
HISTORICAL_MODEL_COUNT = 13

#: Slugs the archived catalogs used.  They exist only to read archived
#: evidence; they are never dispatched, routed to, or fallen back to.
HISTORICAL_SLUGS = {'A': 'gpt-6.1-sol', 'B': 'deepseek/deepseek-v4-pro'}

UTILITY_OFF = ('features.code_mode', 'features.code_mode_only', 'tools.experimental_request_user_input.enabled',
    'tools.update_plan.enabled', 'features.current_time_reminder', 'features.sleep_tool', 'features.view_image',
    'features.deferred_executor', 'features.request_permissions_tool', 'features.token_budget',
    'features.send_message_to_user_async', 'features.image_generation', 'features.tool_suggest', 'features.goals',
    'features.skill_search', 'features.system_proxy_fallback', 'features.respect_system_proxy',
    'agents.enabled', 'features.multi_agent_v2')

TOOL_FIELD_OVERRIDES = {'tool_mode': 'direct', 'experimental_supported_tools': [],
    'apply_patch_tool_type': None, 'supports_search_tool': False}


@dataclass(frozen=True, slots=True)
class CatalogPolicy:
    directory: Path
    hashes: tuple[str, str, str]

    @property
    def effective(self) -> Path:
        return self.directory / 'catalog.effective.json'


def check_ancestors(path: Path, boundary: Path) -> None:
    current = path
    while True:
        if current.is_symlink() or current.is_junction():
            raise LabError('path_forbidden', 'catalog ancestor is a reparse point')
        if current == boundary:
            return
        if current.parent == current:
            raise LabError('path_forbidden', 'catalog ancestor boundary not reached')
        current = current.parent


def _installed_source() -> Path:
    return Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'models.json'


def _differences(original: JsonObject, index: int) -> list:
    return [{'pointer': f'/models/{index}/{field}', 'oldPresent': field in original['models'][index],
             'old': original['models'][index].get(field), 'new': value}
            for field, value in TOOL_FIELD_OVERRIDES.items()]


def derive(directory: Path, context, *, launch_config_hash: str) -> CatalogPolicy:
    """Derive the sealed live catalog policy for one role directory.

    Only the currently registered live catalog may be derived.  Archived
    catalogs are readable evidence, never a live source.
    """
    from .current_routes import require_live_routes
    require_live_routes()
    campaign, call, role, stage = (context[k] for k in ('campaign', 'call', 'role', 'stage'))
    if role not in SLUGS or stage not in {'propose', 'challenge', 'assessment'}:
        raise LabError('isolation_failed', 'unregistered catalog role or stage')
    if directory.resolve() != role_directory(campaign, call).resolve() or directory.is_symlink() or directory.is_junction():
        raise LabError('path_forbidden', 'catalog escaped owned role directory')
    check_ancestors(directory, Path(os.environ['LOCALAPPDATA']))
    source = _installed_source()
    raw = source.read_bytes()
    if digest(raw) not in LIVE_REGISTRATIONS:
        raise LabError('isolation_failed', 'registered live catalog changed')
    original = strict(raw)
    if (set(original) != {'models'} or not isinstance(original['models'], list) or
            len(original['models']) != CATALOG_MODEL_COUNT):
        raise LabError('isolation_failed', 'registered catalog structure changed')
    slugs = [item.get('slug') for item in original['models']]
    if len(set(slugs)) != len(slugs) or any(slug not in slugs for slug in SLUGS.values()):
        raise LabError('isolation_failed', 'catalog slug missing or duplicated')
    index = slugs.index(SLUGS[role])
    effective = copy.deepcopy(original)
    differences = _differences(original, index)
    for field, value in TOOL_FIELD_OVERRIDES.items():
        effective['models'][index][field] = value
    policy = directory / 'catalog-policy'
    policy.mkdir(exist_ok=False)
    seal(policy / 'catalog.original.json', raw)
    effective_raw = canonical(effective)
    seal(policy / 'catalog.effective.json', effective_raw)
    _, fixed = fixed_cli()
    sidecar = {'kind': 'administrator_run_tool_override', 'schemaVersion': 1, 'design': 'DES-024 section 12',
        'campaign': campaign, 'call': call, 'role': role, 'stage': stage, 'createdAt': utc(),
        'sourcePath': str(source), 'sourceNature': 'installed catalog; not provider identity',
        'sourceRawHash': digest(raw), 'sourceRegistrationVersion': REGISTRATIONS[digest(raw)],
        'effectiveRawHash': digest(effective_raw),
        'sourceSemanticHash': digest(canonical(original)), 'effectiveSemanticHash': digest(canonical(effective)),
        'slug': SLUGS[role], 'entryIndex': index, 'differences': differences, 'fixedCliHash': fixed['sha256'],
        'fixedCliVersion': fixed['versionOutput'], 'launchConfigHash': launch_config_hash,
        'policyHash': digest(canonical({'design': 'DES-024 section 12', 'utilityOff': list(UTILITY_OFF), 'differences': differences}))}
    seal(policy / 'override.json', canonical(sidecar))
    sealed = CatalogPolicy(policy, tuple(sha256(policy / name) for name in
                           ('catalog.original.json', 'catalog.effective.json', 'override.json')))
    verify(sealed)
    return sealed


def _verify_common(sealed: CatalogPolicy):
    policy, directory = sealed.directory, sealed.directory.parent
    check_ancestors(policy, Path(os.environ['LOCALAPPDATA']))
    if policy.is_symlink() or policy.is_junction() or policy.resolve().parent != directory.resolve():
        raise LabError('path_forbidden', 'catalog policy path escaped owned directory')
    files = [policy / name for name in ('catalog.original.json', 'catalog.effective.json', 'override.json')]
    if any(path.is_symlink() or path.is_junction() or path.resolve().parent != policy.resolve() for path in files):
        raise LabError('path_forbidden', 'catalog artifact path escaped owned directory')
    if tuple(sha256(path) for path in files) != sealed.hashes:
        raise LabError('artifact_corrupt', 'sealed catalog or complete sidecar changed')
    original, effective, sidecar = [strict(path.read_bytes()) for path in files]
    actual_source = sha256(files[0])
    if (actual_source not in REGISTRATIONS or
            sidecar.get('sourceRegistrationVersion') != REGISTRATIONS.get(actual_source) or
            actual_source != sidecar['sourceRawHash'] or sha256(files[1]) != sidecar['effectiveRawHash']):
        raise LabError('artifact_corrupt', 'catalog source or effective hash changed')
    index = sidecar['entryIndex']
    expected = copy.deepcopy(original)
    expected['models'][index].update(TOOL_FIELD_OVERRIDES)
    differences = _differences(original, index)
    if effective != expected or sidecar['differences'] != differences:
        raise LabError('isolation_failed', 'catalog contains changes beyond authorized tool fields')
    return original, effective, sidecar


def verify(sealed: CatalogPolicy) -> None:
    """Verify a live catalog policy against the currently registered catalog."""
    original, _, sidecar = _verify_common(sealed)
    actual_source = sha256(sealed.directory / 'catalog.original.json')
    if actual_source not in LIVE_REGISTRATIONS:
        raise LabError('isolation_failed', 'archived catalog is not a live catalog policy')
    if len(original.get('models', [])) != CATALOG_MODEL_COUNT:
        raise LabError('isolation_failed', 'live catalog model count changed')
    source = _installed_source()
    if sidecar['sourcePath'] != str(source):
        raise LabError('artifact_corrupt', 'installed catalog is not the registered live original')
    if sha256(source) != actual_source:
        raise LabError('artifact_corrupt', 'installed catalog is not the registered live original')
    role = sidecar['role']
    if (role not in SLUGS or original['models'][sidecar['entryIndex']]['slug'] != SLUGS[role] or
            sidecar['slug'] != SLUGS[role]):
        raise LabError('isolation_failed', 'catalog role slug mismatch')


def verify_historical(sealed: CatalogPolicy) -> None:
    """Verify an archived catalog policy.

    Archived policies keep their own sealed original.  The installed catalog
    may have advanced since; it only has to remain a registered original.
    """
    original, _, sidecar = _verify_common(sealed)
    actual_source = sha256(sealed.directory / 'catalog.original.json')
    if actual_source not in HISTORICAL_REGISTRATIONS:
        raise LabError('isolation_failed', 'catalog is not an archived historical policy')
    if len(original.get('models', [])) != HISTORICAL_MODEL_COUNT:
        raise LabError('isolation_failed', 'archived catalog model count changed')
    historical_source = Path(sidecar['sourcePath'])
    if historical_source.is_file() and sha256(historical_source) not in REGISTRATIONS:
        raise LabError('artifact_corrupt', 'archived catalog source is not a registered original')
    role = sidecar['role']
    if role not in HISTORICAL_SLUGS or original['models'][sidecar['entryIndex']]['slug'] != HISTORICAL_SLUGS[role]:
        raise LabError('isolation_failed', 'archived catalog role slug mismatch')


def apply(argv: list[str], effective: Path) -> list[str]:
    result = argv[:-1]
    keys = [argv[i + 1].split('=', 1)[0] for i, value in enumerate(argv[:-1]) if value == '-c']
    if len(keys) != len(set(keys)) or any(key in keys for key in (*UTILITY_OFF, 'model_catalog_json')):
        raise LabError('config_invalid', 'catalog policy override key duplicated')
    for key in UTILITY_OFF:
        result += ['-c', key + '=false']
    return result + ['-c', 'model_catalog_json=' + json.dumps(str(effective.resolve())), '-']
