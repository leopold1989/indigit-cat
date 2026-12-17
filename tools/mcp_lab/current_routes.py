"""Identity checks for the optional lab's experiment routes.

A is disabled. B retains the historical provider, adapter and effort needed
to interpret recorded experiments. Repository agent profiles are separate
and leave model selection to the authorized runtime.
"""

import re

from .errors import LabError
from .json_types import JsonObject

EFFORT = 'high'

#: Slugs that must never be dispatched, routed to, or silently fallen back to.
RETIRED_SLUGS = ('gpt-6-sol', 'gpt-6-luna', 'gpt-5.6-sol',
                 'gpt-5.6-terra', 'gpt-5.6-luna', 'gpt-5.5', 'deepseek/deepseek-v4-pro',
                 'deepseek/deepseek-reasoner', 'deepseek/deepseek-v4-flash-vision-exp')

#: Lab route A is disabled; B is retained for historical identity only.
#: The whole live A/B lab is disabled until an authorized replacement exists.
CURRENT_ROUTES: JsonObject = {
    'A': {'slug': None, 'family': None, 'disabled': True},
    'B': {
        'slug': 'deepseek/deepseek-v4-flash',
        'family': 'DeepSeek',
        'provider': 'deepseek',
        'adapter': 'openai-responses',
        'effort': EFFORT,
        # The provider reports no effective or wire effort at all.  The
        # requested effort is the only observable one; a fabricated value
        # would be a lie and a missing requested value is a real failure.
        'effortContract': 'requested-only',
        'selectedModel': 'deepseek-v4-flash',
        # The gateway resolves the requested slug to the served alias deepseek-flash.
        'resolvedModels': ('deepseek-v4-flash', 'deepseek-flash'),
    },
}

ROLES = ('A', 'B')


def route(role: str) -> JsonObject:
    if role not in CURRENT_ROUTES:
        raise KeyError(role)
    entry = CURRENT_ROUTES[role]
    if (entry.get('disabled') or not isinstance(entry.get('slug'), str) or
            not entry['slug'].strip() or is_retired(entry['slug'])):
        raise LabError('isolation_failed', 'lab route disabled, missing or retired; no replacement authorized')
    return entry


def slug(role: str) -> str:
    return route(role)['slug']


def family(role: str) -> str:
    return route(role)['family']


def provider(role: str) -> str:
    return route(role)['provider']


def adapter(role: str) -> str:
    return route(role)['adapter']


def effort(role: str) -> str:
    return route(role)['effort']


def effort_contract(role: str) -> str:
    return route(role)['effortContract']


def selected_model(role: str) -> str:
    return route(role)['selectedModel']


def resolved_models(role: str) -> tuple[str, ...]:
    return route(role)['resolvedModels']


def families() -> dict[str, str]:
    return {role: route(role)['family'] for role in ROLES}


def slugs() -> dict[str, str]:
    return {role: route(role)['slug'] for role in ROLES}


def is_retired(value: str) -> bool:
    if not isinstance(value, str):
        return False
    normalized = value.lower()
    return (normalized in RETIRED_SLUGS or
            bool(re.search(r'(?:^|[/_-])glm', normalized)) or
            bool(re.search(r'(?:^|[/_-])deepseek-v4-pro(?:[-_.0-9]|$)', normalized)))


def require_live_routes() -> None:
    if any(CURRENT_ROUTES[role].get('disabled') for role in ROLES):
        raise LabError('isolation_failed', 'live A/B lab disabled: GLM retired, no replacement authorized; zero external dispatch')
    if any(not isinstance(CURRENT_ROUTES[role].get('slug'), str) or
           not CURRENT_ROUTES[role]['slug'].strip() or is_retired(CURRENT_ROUTES[role]['slug']) for role in ROLES):
        raise LabError('isolation_failed', 'missing or retired live model rejected; zero external dispatch')
