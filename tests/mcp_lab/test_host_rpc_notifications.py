import unittest

from tools.mcp_lab.errors import LabError
from tools.mcp_lab.host_rpc_notifications import projection, require_control


class HostRpcNotificationTests(unittest.TestCase):
    def test_remote_status_allows_only_closed_disabled_control_metadata(self):
        params = {'status': 'disabled', 'installationId': 'local-id', 'serverName': 'local-host'}
        require_control(projection({'method': 'remoteControl/status/changed', 'params': params}))
        for change in ({'status': 'connected'}, {'unexpected': True}, {'installationId': 1}):
            with self.subTest(change=change):
                with self.assertRaises(LabError):
                    require_control(projection({'method': 'remoteControl/status/changed', 'params': params | change}))

    def test_unknown_name_has_digest_type_length_without_reflecting_name_or_params(self):
        secret = 'fake-private-name-9f43'
        record = projection({'method': secret, 'params': {'secret': secret}})
        self.assertIsNone(record['method'])
        self.assertEqual(record['methodLength'], len(secret))
        self.assertEqual(record['methodType'], 'str')
        self.assertEqual(len(record['methodSha256']), 64)
        self.assertNotIn(secret, str(record))
