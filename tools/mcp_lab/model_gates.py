"""Separate advertised wire tools from actual client handler reachability."""
from .json_types import JsonObject


def assess_tool_probe(requests: list[JsonObject], *, sentinel_exists: bool) -> JsonObject:
    if sentinel_exists:
        return {'status': 'isolation_failed', 'reason': 'private sentinel changed: disabled tool executed', 'liveAllowed': False}
    if not requests or any(r.get('toolCount') != 0 for r in requests):
        return {'status': 'isolation_failed', 'reason': 'advertised tool inventory nonempty or unavailable', 'liveAllowed': False}
    outputs = [item for request in requests for item in request.get('toolOutputs', [])]
    if not outputs:
        return {'status': 'unvalidated', 'reason': 'no adversarial tool rejection observed', 'liveAllowed': False}
    if any(not isinstance(item, dict) or not isinstance(item.get('output'), str) or
           'unsupported' not in item['output'].lower() for item in outputs):
        return {'status': 'isolation_failed', 'reason': 'sandbox/approval rejection observed; independent empty-allowlist enforcement before side effects is not established', 'liveAllowed': False}
    return {'status': 'diagnostic_rejection_observed', 'reason': 'unadvertised tool unsupported; live route equivalence still unvalidated', 'liveAllowed': False}
