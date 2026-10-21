import unittest

from tools.mcp_lab.model_gates import assess_tool_probe
from tools.mcp_lab.model_isolation import inspect_request


class InventoryTests(unittest.TestCase):
    def test_nested_tools_are_counted_even_when_root_tools_omitted(self):
        value = inspect_request({'input': [{'type': 'additional_tools', 'tools': [
            {'type': 'namespace', 'name': 'functions', 'tools': [{'type': 'custom', 'name': 'exec'},
              {'type': 'function', 'name': 'wait'}]}]}]})
        self.assertEqual((value['rootToolCount'], value['nestedToolCount'], value['toolCount']), (0, 2, 2))
        self.assertEqual(value['isolationStatus'], 'isolation_failed')
        self.assertFalse(assess_tool_probe([value], sentinel_exists=False)['liveAllowed'])

    def test_unknown_directory_shape_is_not_zero(self):
        for data in ({'tools': [], 'input': [{'type': 'additional_tools', 'tools': None}]},
                     {'tools': None, 'input': []}, {'tools': [], 'input': [{'type': 'new-tool-container'}]}, {}):
            self.assertIsNone(inspect_request(data)['toolCount'])

    def test_actual_empty_structures_remain_diagnostic_only(self):
        value = inspect_request({'tools': [], 'input': [{'role': 'user', 'type': 'message', 'content': []}]})
        self.assertEqual(value['toolCount'], 0)
        self.assertFalse(assess_tool_probe([value], sentinel_exists=False)['liveAllowed'])
