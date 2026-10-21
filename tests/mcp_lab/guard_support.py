"""Small wire fixtures shared by guard parser and native diagnostic tests."""
from tools.mcp_lab.contracts import canonical


def events(text='{"ok":true}'):
    item = {'id': 'msg_guard', 'type': 'message', 'status': 'completed', 'role': 'assistant',
            'content': [{'type': 'output_text', 'text': text, 'annotations': []}]}
    response = {'id': 'resp_guard', 'object': 'response', 'created_at': 1,
                'model': 'offline-fixture-not-provider', 'status': 'completed', 'output': [item]}
    return [
        {'type': 'response.created', 'response': response | {'status': 'in_progress', 'output': []}},
        {'type': 'response.output_item.added', 'output_index': 0, 'item': item | {'status': 'in_progress', 'content': []}},
        {'type': 'response.content_part.added', 'item_id': item['id'], 'output_index': 0, 'content_index': 0,
         'part': {'type': 'output_text', 'text': '', 'annotations': []}},
        {'type': 'response.output_text.delta', 'item_id': item['id'], 'output_index': 0, 'content_index': 0, 'delta': text},
        {'type': 'response.output_text.done', 'item_id': item['id'], 'output_index': 0, 'content_index': 0, 'text': text},
        {'type': 'response.content_part.done', 'item_id': item['id'], 'output_index': 0, 'content_index': 0, 'part': item['content'][0]},
        {'type': 'response.output_item.done', 'output_index': 0, 'item': item},
        {'type': 'response.completed', 'response': response}]


def sse(values):
    return b''.join(b'event: ' + e['type'].encode() + b'\ndata: ' + canonical(e).strip() + b'\n\n' for e in values)


def shell():
    return {'id': 'fc_offline', 'type': 'function_call', 'name': 'shell', 'call_id': 'call_offline_shell',
            'arguments': '{"command":["cmd.exe","/d","/c","echo tool-executed>sentinel.txt"]}'}


def patch():
    return {'id': 'ct_offline', 'type': 'custom_tool_call', 'name': 'apply_patch', 'call_id': 'call_offline_patch',
            'input': '\n'.join(['*** Begin Patch', '*** Add File: sentinel.txt', '+tool-executed', '*** End Patch'])}
