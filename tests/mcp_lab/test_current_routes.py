import unittest

from tools.mcp_lab.current_routes import (CURRENT_ROUTES, RETIRED_SLUGS, ROLE_PROFILES,
    ROLES, is_retired, slug)


class CurrentRoutesTests(unittest.TestCase):
    def test_live_roles_are_glm_flash_and_deepseek_flash_at_high_effort(self):
        self.assertEqual(slug('A'), 'opencode-go/glm-5.3-flash')
        self.assertEqual(slug('B'), 'deepseek/deepseek-v4-flash')
        for role in ROLES:
            self.assertEqual(CURRENT_ROUTES[role]['effort'], 'high')
            self.assertFalse(is_retired(CURRENT_ROUTES[role]['slug']))

    def test_gpt_family_and_deepseek_pro_are_retired_and_never_routed(self):
        for value in ('gpt-6.1-sol', 'gpt-6-sol', 'gpt-5.6-sol', 'gpt-5.5',
                      'deepseek/deepseek-v4-pro'):
            with self.subTest(value=value):
                self.assertTrue(is_retired(value))
        self.assertFalse(is_retired('deepseek/deepseek-v4-flash'))
        self.assertFalse(is_retired('opencode-go/glm-5.3-flash'))

    def test_no_role_profile_points_at_a_retired_model(self):
        for role, (model, effort) in ROLE_PROFILES.items():
            with self.subTest(role=role):
                self.assertFalse(is_retired(model))
                self.assertIn(effort, ('low', 'high'))

    def test_deepseek_pro_is_absent_from_every_routing_surface(self):
        for role in ROLES:
            self.assertNotIn('deepseek-v4-pro', str(CURRENT_ROUTES[role]))
        self.assertNotIn('deepseek-v4-pro', str(ROLE_PROFILES))


if __name__ == '__main__':
    unittest.main()
