"""Single source of truth for the currently approved model routes.

By user decision (2026-10-24) the allowed agent models are ``gpt-6.1-sol``,
``gpt-6-astra`` (production hard problems only) and
``deepseek/deepseek-v4-flash``.  ``deepseek-v4-pro`` and the GLM family are
retired for agent dispatch.  Every module that pins a model slug, family,
provider, adapter, reasoning effort or identity expectation reads it from
here so a stale reference cannot survive in one corner of the lab.

``CURRENT_ROUTES`` describes the optional lab's two live campaign roles, whose
provider/adapter/effort contracts were verified against its own gateway; it is
not the agent dispatch table.  ``ROLE_PROFILES`` describes the repository
agent routing table that the Codex TOML cards, the Copilot CLI profiles and
the routing documents all mirror.
"""

from .json_types import JsonObject

EFFORT = 'high'

#: Reasoning effort for location searches and command logs.
EFFORT_LOW = 'low'

#: Slugs that must never be dispatched, routed to, or silently fallen back to.
RETIRED_SLUGS = ('gpt-6-sol', 'gpt-6-luna', 'gpt-5.6-sol',
                 'gpt-5.6-terra', 'gpt-5.6-luna', 'gpt-5.5', 'deepseek/deepseek-v4-pro',
                 'deepseek/deepseek-reasoner', 'deepseek/deepseek-v4-flash-vision-exp')

#: Optional lab campaign routes.  These stay pinned to the gateway contracts
#: verified for the lab; they are not the agent dispatch table below.
CURRENT_ROUTES: JsonObject = {
    'A': {
        'slug': 'opencode-go/glm-5.3-flash',
        'family': 'GLM',
        'provider': 'opencode-go',
        'adapter': 'openai-chat',
        'effort': EFFORT,
        # The gateway normalizes the requested effort and reports it on the
        # wire, so a missing effective or wire effort is a real failure.
        'effortContract': 'requested-and-effective',
        'selectedModel': 'glm-5.3-flash',
        'resolvedModels': ('glm-5.3-flash',),
    },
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

#: Repository agent routing table.  Values are (model, reasoning effort).
#: Codex TOML cards use the provider-qualified slug; Copilot CLI profiles use
#: the bare model name of the same entry.
ROLE_PROFILES: JsonObject = {
    'vehicle-lead': ('gpt-6.1-sol', EFFORT),
    'requirements-analyst': ('gpt-6.1-sol', EFFORT),
    'physics-architect': ('gpt-6.1-sol', EFFORT),
    'cpp-implementer': ('gpt-6.1-sol', EFFORT),
    'ux-designer': ('gpt-6.1-sol', EFFORT),
    'simulation-reviewer': ('deepseek/deepseek-v4-flash', EFFORT),
    'twin-validation-pm': ('deepseek/deepseek-v4-flash', EFFORT),
    'reference-researcher': ('deepseek/deepseek-v4-flash', EFFORT),
    'code-explorer': ('deepseek/deepseek-v4-flash', EFFORT_LOW),
    'build-runner': ('deepseek/deepseek-v4-flash', EFFORT_LOW),
}


def route(role: str) -> JsonObject:
    if role not in CURRENT_ROUTES:
        raise KeyError(role)
    return CURRENT_ROUTES[role]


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
    return {role: CURRENT_ROUTES[role]['family'] for role in ROLES}


def slugs() -> dict[str, str]:
    return {role: CURRENT_ROUTES[role]['slug'] for role in ROLES}


def is_retired(value: str) -> bool:
    return value in RETIRED_SLUGS
