import base64
import hashlib
import json
import os
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from prototype_http_support import CLI, live_service
from tools.mcp_lab import prototype_backend


def scenario(campaign_id: str, config: str = "ice-assumed.json") -> dict:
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


async def wait_job(client: Client, job_id: str) -> dict:
    deadline = anyio.current_time() + 25
    while True:
        result = (await client.call_tool("get_job", {"jobId": job_id})).structured_content
        assert result["ok"], result
        status = result["result"]
        if status["stage"] == "terminal":
            return status
        if anyio.current_time() >= deadline:
            raise AssertionError(f"job did not become terminal: {status}")
        await anyio.sleep(.03)


async def download_artifact(client: Client, job_id: str, artifact_id: str) -> dict:
    chunks = []
    offset = 0
    pages = 0
    artifact_sha256 = None
    total_bytes = None
    while True:
        page = (await client.call_tool("get_artifact", {
            "jobId": job_id, "artifactId": artifact_id,
            "offset": offset, "limit": 16384,
        })).structured_content
        assert page["ok"], page
        body = page["result"]
        raw = base64.b64decode(body["data"])
        chunks.append(raw)
        pages += 1
        artifact_sha256 = body["sha256"]
        total_bytes = body["totalBytes"]
        offset = body["nextOffset"]
        if offset is None:
            break
    downloaded = b"".join(chunks)
    return {
        "sha256": hashlib.sha256(downloaded).hexdigest(),
        "declaredSha256": artifact_sha256,
        "bytes": len(downloaded),
        "declaredBytes": total_bytes,
        "pages": pages,
    }


class PrototypeHttpE2E(unittest.TestCase):
    def test_real_submit_get_artifact_and_replay(self):
        if not CLI.is_file():
            self.skipTest("macOS vehicle_cli is not built")
        qa_root = os.environ.get("MCP_LAB_QA")
        if qa_root:
            directory = Path(qa_root) / "runtime"
            directory.mkdir(parents=True, exist_ok=False)
            temporary = None
        else:
            temporary = tempfile.TemporaryDirectory(prefix="prototype-http-")
            directory = Path(temporary.name)
            self.addCleanup(temporary.cleanup)
        receipt = {}
        with (temporary if temporary is not None else nullcontext()):
            with live_service(Path(directory) / "service") as service:
                async def exercise():
                    headers = {"Authorization": "Bearer " + service["tokens"]["operator"]}
                    async with httpx2.AsyncClient(headers=headers, trust_env=False) as http:
                        async with Client(
                                streamable_http_client(service["url"], http_client=http),
                                mode="legacy") as client:
                            capabilities = (await client.call_tool("capabilities")).structured_content
                            self.assertTrue(capabilities["ok"], capabilities)
                            self.assertTrue(capabilities["result"]["prototype"]["available"])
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
            cleanup = json.loads((Path(qa_root) / "runtime" / "service" / "http-cleanup.json").read_text())
            receipt["cleanup"] = cleanup
            (Path(qa_root) / "http-e2e.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    unittest.main()
