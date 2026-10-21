import unittest

import anyio

from tcp_support import tcp_service
from tools.mcp_lab.client import call, connected
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.service_identity import active_service


class ClientErrors(unittest.TestCase):
    def test_business_failure_retains_lab_error_through_sdk_cleanup(self):
        with tcp_service(self) as (_, store, campaign_id, _, _, _):
            descriptor = active_service(store)
            async def exercise():
                async with connected(descriptor, 'operator') as client:
                    await call(client, 'submit_case', {'campaignId': campaign_id,
                        'idempotencyKey': 'invalid-input', 'scenario': {'invalid': 'schema'}})
            with self.assertRaises(LabError) as rejected:
                anyio.run(exercise)
            self.assertEqual(rejected.exception.code, 'schema_invalid')
