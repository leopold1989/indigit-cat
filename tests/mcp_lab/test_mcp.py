import copy
import json
import time
import unittest

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tcp_support import tcp_service
from test_runner import change
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.store_types import uid

TOOLS = {"capabilities", "submit_case", "get_job", "cancel_job", "resume_job",
         "get_artifact", "replay_case", "submit_assessment"}


async def wait_job(client, job_id):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        response = await client.call_tool("get_job", {"jobId": job_id})
        data = response.structured_content
        if not data["ok"]:
            raise AssertionError(data)
        if data["result"]["executionStatus"] not in {"queued", "running"}:
            return data["result"]
        await anyio.sleep(.03)
    raise AssertionError("real native job did not finish within 25 seconds")


class McpTests(unittest.TestCase):
    def test_two_clients_real_tcp_modern_and_legacy(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            async def exercise(mode):
                wire = []

                async def capture(request):
                    if request.method == "POST":
                        wire.append({"headers": {k: v for k, v in request.headers.items() if k.lower() in
                            {"host", "mcp-protocol-version", "mcp-method", "mcp-name", "mcp-session-id"}},
                            "body": json.loads(request.content)})

                async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + tokens["operator"]}, trust_env=False,
                    event_hooks={"request": [capture]}) as http_a, httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + tokens["operator"]}, trust_env=False,
                    event_hooks={"request": [capture]}) as http_b:
                    async with Client(streamable_http_client(url, http_client=http_a), mode=mode) as a, \
                               Client(streamable_http_client(url, http_client=http_b), mode=mode) as b:
                        listed = await a.list_tools()
                        self.assertEqual({t.name for t in listed.tools}, TOOLS)
                        cap_a = (await a.call_tool("capabilities")).structured_content
                        cap_b = (await b.call_tool("capabilities")).structured_content
                        self.assertTrue(cap_a["ok"], cap_a)
                        self.assertEqual(cap_a["result"]["backendId"], cap_b["result"]["backendId"])
                        data = change(scenario("extended"), durationS=.02)
                        data.update(caseId=uid(), campaignId=campaign_id)
                        args = {"campaignId": campaign_id, "idempotencyKey": "tcp-" + mode, "scenario": data}
                        first = (await a.call_tool("submit_case", args)).structured_content
                        self.assertTrue(first["ok"], first)
                        same = (await b.call_tool("submit_case", args)).structured_content
                        job_id = first["result"]["jobId"]
                        self.assertEqual(job_id, same["result"]["jobId"])
                        self.assertTrue(same["result"]["deduplicated"])
                        altered = copy.deepcopy(args)
                        altered["scenario"]["seed"] += 1
                        conflict = await b.call_tool("submit_case", altered)
                        self.assertTrue(conflict.is_error)
                        self.assertEqual(conflict.structured_content["error"]["code"], "idempotency_conflict")
                        status = await wait_job(b, job_id)
                        self.assertEqual(status["executionStatus"], "succeeded", status)
                        artifact = status["artifactIds"][0]
                        page = (await b.call_tool("get_artifact", {"jobId": job_id, "artifactId": artifact, "offset": 0, "limit": 7})).structured_content
                        self.assertTrue(page["ok"], page)
                        eof = await b.call_tool("get_artifact", {"jobId": job_id, "artifactId": artifact,
                            "offset": page["result"]["totalBytes"], "limit": 7})
                        self.assertEqual(eof.structured_content["result"]["data"], "")
                        invalid = await b.call_tool("get_artifact", {"jobId": job_id, "artifactId": artifact, "offset": -1, "limit": 65537})
                        self.assertTrue(invalid.is_error)
                        replay = (await b.call_tool("replay_case", {"jobId": job_id, "idempotencyKey": "replay-" + mode})).structured_content
                        self.assertTrue(replay["ok"], replay)
                        replay_id = replay["result"]["jobId"]
                    async with Client(streamable_http_client(url, http_client=http_b), mode=mode) as reopened:
                        replay_status = await wait_job(reopened, replay_id)
                        self.assertEqual(replay_status["executionStatus"], "succeeded", replay_status)
                        replay_same = (await reopened.call_tool("replay_case", {"jobId": job_id, "idempotencyKey": "replay-" + mode})).structured_content
                        self.assertEqual(replay_same["result"]["jobId"], replay_id)
                methods = [r["body"].get("method") for r in wire]
                actual = cap_a["result"]["actualProtocolVersion"]
                if mode == "auto":
                    self.assertIn("server/discover", methods)
                    self.assertNotIn("initialize", methods)
                    self.assertEqual(actual, "2026-07-28")
                    for request in wire:
                        self.assertNotIn("mcp-session-id", request["headers"])
                        if request["body"].get("method") != "server/discover":
                            meta = request["body"]["params"]["_meta"]
                            self.assertTrue(all("io.modelcontextprotocol/" + key in meta for key in
                                ("protocolVersion", "clientInfo", "clientCapabilities")))
                else:
                    self.assertIn("initialize", methods)
                    self.assertNotEqual(actual, "2026-07-28")
                (root / ("wire-" + mode + ".json")).write_bytes(canonical({"mode": mode, "actualProtocolVersion": actual, "requests": wire}))
            anyio.run(exercise, "auto")
            anyio.run(exercise, "legacy")
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 4)
                self.assertEqual(db.execute("SELECT count(*) FROM model_calls").fetchone()[0], 0)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_reject_security_paths_body_and_role(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            async def exercise():
                receipts = []
                async with httpx2.AsyncClient(trust_env=False) as http:
                    requests = [({}, url, b"{}", 401), ({"Authorization": "Bearer wrong"}, url, b"{}", 403),
                        ({"Host": "127.0.0.1"}, url, b"{}", 403), ({"Origin": "https://evil.example"}, url, b"{}", 403),
                        ({}, url + "/else", b"{}", 404)]
                    for extra, target, body, expected in requests:
                        headers = {"Authorization": "Bearer " + tokens["operator"], **extra}
                        if expected == 401:
                            headers.pop("Authorization")
                        response = await http.post(target, headers=headers, content=body)
                        receipts.append({"status": response.status_code, "expected": expected, "response": response.text})
                        self.assertEqual(response.status_code, expected)
                    for body, expected in ((b'{"x":1,"x":2}', 400), (b'{"x":NaN}', 400), (b"x" * 262145, 413)):
                        response = await http.post(url, headers={"Authorization": "Bearer " + tokens["operator"]}, content=body)
                        self.assertEqual(response.status_code, expected)
                        receipts.append({"status": response.status_code, "expected": expected})
                async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + tokens["reader"]}, trust_env=False) as http:
                    async with Client(streamable_http_client(url, http_client=http)) as client:
                        data = change(scenario(), durationS=.02)
                        rejected = await client.call_tool("submit_case", {"campaignId": campaign_id, "idempotencyKey": "denied", "scenario": data})
                        self.assertTrue(rejected.is_error)
                        self.assertEqual(rejected.structured_content["error"]["code"], "auth_forbidden")
                (root / "security-results.json").write_bytes(canonical(receipts))
            anyio.run(exercise)
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
