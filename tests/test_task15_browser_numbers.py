"""Browser response comparison uses binary64; exact ownership still uses native identities."""
from __future__ import annotations

import json
import math
import unittest

from tools import three_qa as qa
from tools.three_qa_native_ui import browser_json_numbers


class BrowserNumberTests(unittest.TestCase):
    def test_browser_filetime_roundtrip_matches_without_numeric_tolerance(self):
        original = json.loads('{"process":{"creationFileTime":134382856264456209}}')
        transferred = json.loads('{"process":{"creationFileTime":134382856264456210}}')
        self.assertNotEqual(original, transferred)
        self.assertEqual(browser_json_numbers(original), browser_json_numbers(transferred))
        changed = {'process': {'creationFileTime': 134382856264456240}}
        self.assertNotEqual(browser_json_numbers(original), browser_json_numbers(changed))

    def test_safe_integer_and_physical_value_changes_are_not_rounded_away(self):
        original = {'generation': 2, 'values': [1.25, 100, -9007199254740991]}
        self.assertEqual(browser_json_numbers(original), original)
        for changed in (
            {'generation': 3, 'values': original['values']},
            {'generation': 2, 'values': [math.nextafter(1.25, math.inf), 100, -9007199254740991]},
            {'generation': 2, 'values': [1.25, 101, -9007199254740991]},
            {'generation': 2, 'values': [1.25, 100, -9007199254740990]},
        ):
            with self.subTest(changed=changed):
                self.assertNotEqual(browser_json_numbers(original), browser_json_numbers(changed))

    def test_strings_booleans_null_arrays_and_zero_signs_are_preserved(self):
        original = {'value': ['134382856264456209', True, False, None, -0.0, 0]}
        projected = browser_json_numbers(original)
        self.assertEqual(projected, original)
        self.assertIs(projected['value'][1], True)
        self.assertIs(projected['value'][2], False)
        self.assertIsNone(projected['value'][3])
        self.assertEqual(math.copysign(1, projected['value'][4]), -1)
        self.assertEqual(math.copysign(1, projected['value'][5]), 1)
        self.assertIsNot(projected, original)

    def test_nonfinite_or_overflow_is_explicitly_rejected(self):
        for number in (float('nan'), float('inf'), -float('inf'), 10**400):
            with self.subTest(number=number):
                with self.assertRaisesRegex(qa.QaError, 'finite binary64'):
                    browser_json_numbers({'nested': [number]})


if __name__ == '__main__':
    unittest.main()
