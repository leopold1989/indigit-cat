from .errors import LabError
from .guard_schema import EVENT_TYPES, MESSAGE, REASONING, RESPONSE, event_schema, validate
from .guard_wire import BODY_BYTES, digest
from .guard_frames import boundary, frame
from .guard_secret import SecretScan


DIAGNOSTIC_TYPES = EVENT_TYPES | frozenset({'response.metadata',
    'responsesapi.websocket_timing', 'response.queued', 'response.failed', 'response.incomplete', 'error',
    'response.created', 'response.in_progress', 'response.completed', 'response.output_item.added',
    'response.output_item.done', 'response.output_text.delta', 'response.output_text.done'})
DIAGNOSTIC_KEYS = frozenset({'type', 'headers', 'metadata', 'response_id', 'sequence_number', 'rate_limits',
    'credits', 'metered_limit_name', 'limit_name', 'primary', 'secondary', 'tertiary', 'used_percent',
    'window_minutes', 'reset_at', 'resets_at', 'has_credits', 'unlimited', 'balance', 'plan_type',
    'openai_verification_recommendation', 'openai_chatgpt_moderation_metadata', 'safety_buffering', 'error'})
DIAGNOSTIC_HEADERS = frozenset({'retry-after', 'x-request-id', 'openai-request-id', 'x-codex-turn-state',
    'openai-model', 'x-models-etag', 'x-reasoning-included', 'x-codex-credits-has-credits',
    'x-codex-credits-unlimited', 'x-codex-credits-balance', 'x-codex-promo-message',
    'x-codex-safety-buffering-enabled', 'x-codex-safety-buffering-faster-model'})
DIAGNOSTIC_KEYS = DIAGNOSTIC_KEYS | frozenset(RESPONSE['properties']) | frozenset(MESSAGE['properties']) | frozenset(REASONING['properties']) | frozenset({'response', 'item', 'item_id', 'output_index', 'content_index', 'summary_index', 'part', 'delta'})
DIAGNOSTIC_KEYS = DIAGNOSTIC_KEYS | frozenset({'image_gen', 'web_search', 'num_requests', 'input_tokens',
    'output_tokens', 'total_tokens', 'input_tokens_details', 'output_tokens_details', 'text_tokens', 'image_tokens'})


def shape(value, depth=0):
    if isinstance(value, dict) and depth < 4:
        known = DIAGNOSTIC_KEYS | DIAGNOSTIC_HEADERS
        return {'fields': {key: shape(item, depth + 1) for key, item in value.items() if key in known},
                'unknownFieldCount': sum(key not in known for key in value)}
    return 'null' if value is None else 'boolean' if type(value) is bool else 'number' if isinstance(value, (int, float)) else 'string' if isinstance(value, str) else 'array' if isinstance(value, list) else 'object'


class EarlyScan:
    def __init__(self, *, observations=None, private: tuple[bytes, ...] = (), rejected_directory=None) -> None:
        self.raw = bytearray()
        self.observations, self.private = observations if observations is not None else {}, private
        self.rejected_directory = rejected_directory
        self.ordinal = self.offset = 0
        self.failure = self.trigger = None
        self.secrets = SecretScan(private)

    def remember(self, chunk: bytes) -> None:
        self.raw.extend(chunk)
        if len(self.raw) > BODY_BYTES:
            raise LabError('resource_exhausted', 'SSE exceeds 1 MiB')

    def feed(self, chunk: bytes) -> None:
        if self.failure is not None:
            raise self.failure
        try:
            self.remember(chunk)
            raw = bytes(self.raw)
            while (end := boundary(raw, self.offset)) is not None:
                start = self.offset
                self.trigger = None
                current = frame(raw, start, end)
                self.offset = end
                self.secrets.raw(raw[start:end])
                event = current.event
                if event is None:
                    continue
                self.trigger = event
                self.ordinal += 1
                if self.ordinal > 16384:
                    raise LabError('resource_exhausted', 'SSE event count exceeds 16384')
                self.secrets.event(event)
                kind = event.get('type')
                try:
                    validate(event, event_schema(kind))
                except LabError as error:
                    self.observations.setdefault('firstRejectedEvent', {'eventOrdinal': self.ordinal,
                        'byteOffset': start, 'eventBytes': end - start, 'eventBlockSha256': digest(raw[start:end]),
                        'knownProtocolType': kind if kind in DIAGNOSTIC_TYPES else None,
                        'typeClass': 'registered-schema' if kind in EVENT_TYPES else 'fixed-source-known' if kind in DIAGNOSTIC_TYPES else 'unregistered',
                        'shape': shape(event), 'valuesRecorded': False, 'schemaValidation': error.diagnostic})
                    raise
        except LabError as error:
            self.failure = error
            self.observations['admissionRejected'] = True
            raise

    def capture(self, *, check, binding, eof_observed: bool, authority=None) -> None:
        from .guard_rejected_capture import capture
        capture(self, check=check, binding=binding, eof_observed=eof_observed, authority=authority)
