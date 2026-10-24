from tools.mcp_lab.current_routes import selected_model


def prelude(model: str | None = None):
    model = model or selected_model('A')
    return [{'type': 'codex.rate_limits', 'plan_type': 'plus',
        'rate_limits': {'allowed': True, 'limit_reached': False, 'primary': {'used_percent': 0,
            'window_minutes': 300, 'reset_after_seconds': 10, 'reset_at': 10}, 'secondary': None},
        'code_review_rate_limits': None, 'additional_rate_limits': None,
        'credits': {'has_credits': False, 'unlimited': False, 'balance': '0'}, 'promo': None},
        {'type': 'codex.response.metadata', 'headers': {'openai-model': model,
            'x-request-id': 'fake-upstream-request-id', 'x-codex-turn-state': 'fake-turn-state'}}]


def zero_tool_metadata():
    return {'frequency_penalty': 0.0, 'presence_penalty': 0.0, 'store': False,
        'tool_usage': {'image_gen': {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0,
            'input_tokens_details': {'text_tokens': 0, 'image_tokens': 0},
            'output_tokens_details': {'image_tokens': 0, 'text_tokens': 0}},
            'web_search': {'num_requests': 0}}}
