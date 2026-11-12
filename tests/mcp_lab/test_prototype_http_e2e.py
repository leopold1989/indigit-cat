import hashlib
import json
import os
import unittest
from uuid import uuid4

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from prototype_http_client import download_artifact, wait_job
from prototype_http_service import CLI, live_service
from support import workspace
from tools.mcp_lab import prototype_backend
from tools.mcp_lab.json_types import JsonObject


def scenario(campaign_id: str, config: str = "ice-assumed.json") -> JsonObject:
    path = prototype_backend.CONFIG_ROOT / config
    return {
        "schemaVersion": prototype_backend.SCENARIO_KIND,
        "campaignId": campaign_id,
        "caseId": str(uuid4()),
        "seed": 42,
        "purpose": "macOS prototype MCP HTTP end-to-end",
        "prototypeConfig": config,
        "prototypeConfigSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "checks": list(prototype_backend.CHECKS),
    }


class PrototypeHttpE2E(unittest.TestCase):
    def test_real_submit_get_artifact_and_replay(self):
        if not CLI.is_file():
            self.skipTest("macOS vehicle_cli is not built")
        qa_root = os.environ.get("MCP_LAB_QA")
        directory = workspace(self)
        receipt = {}
        with live_service(directory / "service") as service:
                async def exercise():
                    headers = {"Authorization": "Bearer " + service["tokens"]["operator"]}
                    async with httpx2.AsyncClient(headers=headers, trust_env=False) as http:
                        async with Client(
                                streamable_http_client(service["url"], http_client=http),
                                mode="legacy") as client:
                            capabilities = (await client.call_tool("capabilities")).structured_content
                            self.assertTrue(capabilities["ok"], capabilities)
                            self.assertTrue(capabilities["result"]["prototype"]["available"])
                            self.assertTrue(capabilities["result"]["prototype"]["study"]["available"])
                            self.assertEqual(capabilities["result"]["campaignId"],
                                             service["campaignId"])
                            self.assertEqual(capabilities["result"]["actualProtocolVersion"],
                                             "2025-11-25")
                            args = {
                                "campaignId": service["campaignId"],
                                "idempotencyKey": "prototype-live-1",
                                "scenario": scenario(service["campaignId"]),
                            }
                            submitted = (await client.call_tool("submit_case", args)).structured_content
                            self.assertTrue(submitted["ok"], submitted)
                            job_id = submitted["result"]["jobId"]
                            duplicate = (await client.call_tool("submit_case", args)).structured_content
                            self.assertEqual(duplicate["result"]["jobId"], job_id)
                            self.assertTrue(duplicate["result"]["deduplicated"])
                            status = await wait_job(client, job_id)
                            self.assertEqual(status["executionStatus"], "succeeded", status)
                            self.assertEqual(status["scientificStatus"], "unvalidated")
                            self.assertEqual(status["recordingStatus"], "complete")
                            self.assertTrue(status["artifactIds"])
                            artifact_id = status["artifactIds"][0]
                            download = await download_artifact(client, job_id, artifact_id)
                            self.assertEqual(download["sha256"], download["declaredSha256"])
                            self.assertEqual(download["bytes"], download["declaredBytes"])
                            replay = (await client.call_tool("replay_case", {
                                "jobId": job_id, "idempotencyKey": "prototype-replay-1",
                            })).structured_content
                            self.assertTrue(replay["ok"], replay)
                            replay_id = replay["result"]["jobId"]
                            replay_status = await wait_job(client, replay_id)
                            self.assertEqual(replay_status["executionStatus"], "succeeded")
                            self.assertEqual(replay_status["scientificStatus"], "unvalidated")
                            replay_same = (await client.call_tool("replay_case", {
                                "jobId": job_id, "idempotencyKey": "prototype-replay-1",
                            })).structured_content
                            self.assertTrue(replay_same["result"]["deduplicated"])
                            self.assertEqual(replay_same["result"]["jobId"], replay_id)
                            invalid = scenario(service["campaignId"])
                            invalid["prototypeConfig"] = "../ice-assumed.json"
                            rejected = (await client.call_tool("submit_case", {
                                "campaignId": service["campaignId"],
                                "idempotencyKey": "prototype-path-reject",
                                "scenario": invalid,
                            })).structured_content
                            self.assertFalse(rejected["ok"])
                            self.assertEqual(rejected["error"]["code"], "path_forbidden")
                            extra = scenario(service["campaignId"])
                            extra["shell"] = "touch owned"
                            rejected_shell = (await client.call_tool("submit_case", {
                                "campaignId": service["campaignId"],
                                "idempotencyKey": "prototype-shell-reject",
                                "scenario": extra,
                            })).structured_content
                            self.assertFalse(rejected_shell["ok"])
                            self.assertEqual(rejected_shell["error"]["code"], "schema_invalid")
                            receipt.update({
                                "actualProtocolVersion": capabilities["result"]["actualProtocolVersion"],
                                "campaignId": service["campaignId"],
                                "candidateId": capabilities["result"]["candidateId"],
                                "jobId": job_id,
                                "terminalState": status["executionStatus"],
                                "scientificStatus": status["scientificStatus"],
                                "artifactId": artifact_id,
                                "artifactDownload": download,
                                "replayJobId": replay_id,
                                "replayTerminalState": replay_status["executionStatus"],
                                "duplicateSubmitDeduplicated": duplicate["result"]["deduplicated"],
                                "replayDeduplicated": replay_same["result"]["deduplicated"],
                                "pathTraversalError": rejected["error"]["code"],
                                "extraShellFieldError": rejected_shell["error"]["code"],
                            })
                    async with httpx2.AsyncClient(
                            headers={"Authorization": "Bearer " + service["tokens"]["reader"]},
                            trust_env=False) as reader_http:
                        async with Client(
                                streamable_http_client(service["url"], http_client=reader_http),
                                mode="legacy") as reader:
                            denied = (await reader.call_tool("submit_case", {
                                "campaignId": service["campaignId"],
                                "idempotencyKey": "reader-denied",
                                "scenario": scenario(service["campaignId"]),
                            })).structured_content
                            self.assertFalse(denied["ok"])
                            self.assertEqual(denied["error"]["code"], "auth_forbidden")
                            receipt["readerSubmitError"] = denied["error"]["code"]
                anyio.run(exercise)
                receipt["httpResponses"] = list(service["httpResponses"])
                self.assertGreaterEqual(
                    sum(response["status"] == 200 for response in receipt["httpResponses"]), 8)
                receipt["scientificAcceptance"] = "EXCLUDED"
        if qa_root:
            cleanup = json.loads((directory / "service" / "http-cleanup.json").read_text())
            receipt["cleanup"] = cleanup
            (directory / "http-e2e.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    unittest.main()
