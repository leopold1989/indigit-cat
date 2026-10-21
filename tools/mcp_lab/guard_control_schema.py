from .guard_schema import obj


NONNEGATIVE = {'type': 'integer', 'minimum': 0}
WINDOW = obj({'used_percent': {'type': 'number', 'minimum': 0},
    'window_minutes': {'anyOf': [NONNEGATIVE, {'type': 'null'}]},
    'reset_at': {'anyOf': [NONNEGATIVE, {'type': 'null'}]}, 'reset_after_seconds': NONNEGATIVE}, ['used_percent'])
LIMITS = obj({'allowed': {'type': 'boolean'}, 'limit_reached': {'type': 'boolean'},
    'primary': {'anyOf': [WINDOW, {'type': 'null'}]},
    'secondary': {'anyOf': [WINDOW, {'type': 'null'}]}}, [])
CREDITS = obj({'has_credits': {'type': 'boolean'}, 'unlimited': {'type': 'boolean'},
    'balance': {'type': ['string', 'null'], 'maxLength': 4096}}, ['has_credits', 'unlimited'])
RATE_FIELDS = {'plan_type': {'enum': ['free', 'go', 'plus', 'pro', 'prolite', 'promax', 'team',
    'self_serve_business_prolite', 'self_serve_business_usage_based', 'business', 'ent26',
    'enterprise_cbp_automation', 'enterprise_cbp_usage_based', 'enterprise', 'edu', 'edu_plus', 'edu_pro', 'unknown', None]},
    'rate_limits': {'anyOf': [LIMITS, {'type': 'null'}]}, 'credits': {'anyOf': [CREDITS, {'type': 'null'}]},
    'metered_limit_name': {'type': ['string', 'null'], 'maxLength': 64},
    'limit_name': {'type': ['string', 'null'], 'maxLength': 64},
    'code_review_rate_limits': {'type': 'null'}, 'additional_rate_limits': {'type': 'null'}, 'promo': {'type': 'null'}}

HEADER_NAMES = ('retry-after', 'x-request-id', 'openai-request-id', 'x-codex-turn-state',
    'openai-model', 'x-models-etag', 'x-reasoning-included', 'x-codex-credits-has-credits',
    'x-codex-credits-unlimited', 'x-codex-credits-balance', 'x-codex-promo-message',
    'x-codex-safety-buffering-enabled', 'x-codex-safety-buffering-faster-model', 'x-codex-limit-name') + tuple(
        f'x-codex-{window}-{field}' for window in ('primary', 'secondary', 'tertiary')
        for field in ('used-percent', 'window-minutes', 'reset-at'))
HEADERS = obj({name: {'type': 'string', 'maxLength': 4096, 'pattern': '^[^\\r\\n\\u0000]*$'}
               for name in HEADER_NAMES}, [])
HEADERS['maxProperties'] = 32
