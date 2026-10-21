import copy
import json
import unittest

import anyio

from tcp_support import tcp_service
from tcp_wire import Wire, business_error, observed_native, official
from test_mcp import wait_job
from test_runner import change
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.store_types import uid


class BoundaryTcpTests(unittest.TestCase):
    def test_legacy_session_cross_token_hijack_and_unknown_host_rejected(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            wire = Wire(root / "session-wire.json")
            async def exercise():
                async with official(wire, url, tokens["operator"], "legacy") as (operator, http):
                    cap = await operator.call_tool("capabilities")
                    self.assertEqual(cap.structured_content["result"]["actualProtocolVersion"], "2025-11-25")
                    request = next(e for e in reversed(wire.events) if e["direction"] == "request" and
                        e["body"] and e["body"].get("method") == "tools/call")
                    session = request["headers"]["mcp-session-id"]
                    async with wire.http(tokens["reader"]) as intruder:
                        denied = await intruder.post(url, headers=request["headers"], json=request["body"])
                        self.assertEqual(denied.status_code, 403)
                        denied_delete = await intruder.delete(url, headers={"Mcp-Session-Id": session, "MCP-Protocol-Version": "2025-11-25"})
                        self.assertEqual(denied_delete.status_code, 403)
                    cap = await operator.call_tool("capabilities")
                    self.assertTrue(cap.structured_content["ok"], cap)
                    self.assertIn("cancel", cap.structured_content["result"]["permissions"])
                    initialize = next(e["body"] for e in wire.events if e["direction"] == "request" and
                        e["body"] and e["body"].get("method") == "initialize")
                    unknown = copy.deepcopy(initialize)
                    unknown["params"]["clientInfo"] = {"name": "unverified-test-host", "version": "0.0-test"}
                    denied = await http.post(url, headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}, json=unknown)
                    self.assertEqual(denied.status_code, 403)
                    self.assertEqual(denied.json()["error"], "host_incompatible")
            try:
                anyio.run(exercise)
            finally:
                wire.save(tokens)

    def test_modern_header_method_name_meta_mismatch_rejected(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            wire = Wire(root / "protocol-wire.json")
            async def exercise():
                async with official(wire, url, tokens["operator"]) as (client, http):
                    cap = await client.call_tool("capabilities")
                    self.assertEqual(cap.structured_content["result"]["actualProtocolVersion"], "2026-07-28")
                    valid = next(e for e in reversed(wire.events) if e["direction"] == "request" and
                        e["body"] and e["body"].get("method") == "tools/call")
                    cases = []
                    for field, value in (("mcp-name", "get_job"), ("mcp-method", "tools/list")):
                        headers = dict(valid["headers"])
                        headers[field] = value
                        cases.append((headers, copy.deepcopy(valid["body"])))
                    meta = copy.deepcopy(valid["body"])
                    meta["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] = "2025-11-25"
                    cases.append((dict(valid["headers"]), meta))
                    for headers, body in cases:
                        response = await http.post(url, headers=headers, json=body)
                        self.assertEqual(response.status_code, 400, response.text)
                        self.assertEqual(response.json()["error"]["code"], -32020, response.text)
                    again = await client.call_tool("capabilities")
                    self.assertTrue(again.structured_content["ok"])
                with store.connect() as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
            try:
                anyio.run(exercise)
            finally:
                wire.save(tokens)

    def test_real_http_capacity_128_dedup_full_cancel_frees_slot(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            backend.stop.set()
            backend.thread.join(7)
            self.assertFalse(backend.thread.is_alive())
            wire = Wire(root / "capacity-wire.json")
            async def exercise():
                async with official(wire, url, tokens["operator"]) as (client, _):
                    requests, jobs = [], []
                    for index in range(128):
                        if index % 16 == 0:
                            store.heartbeat(backend.runner.lease)
                        data = change(scenario(), durationS=.002)
                        data.update(caseId=uid(), campaignId=campaign_id)
                        args = {"campaignId": campaign_id, "idempotencyKey": "capacity-" + str(index), "scenario": data}
                        response = (await client.call_tool("submit_case", args)).structured_content
                        self.assertTrue(response["ok"], response)
                        self.assertEqual(response["result"]["state"], "queued")
                        requests.append(args)
                        jobs.append(response["result"]["jobId"])
                    extra = copy.deepcopy(requests[0])
                    extra["idempotencyKey"] = "capacity-extra"
                    extra["scenario"]["caseId"] = uid()
                    business_error(self, await client.call_tool("submit_case", extra), "queue_full")
                    same = (await client.call_tool("submit_case", requests[0])).structured_content
                    self.assertTrue(same["result"]["deduplicated"])
                    self.assertEqual(same["result"]["jobId"], jobs[0])
                    with store.connect() as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 128)
                        self.assertEqual(db.execute("SELECT count(*) FROM operations").fetchone()[0], 128)
                    cancelled = (await client.call_tool("cancel_job", {"jobId": jobs[0]})).structured_content
                    self.assertTrue(cancelled["result"]["terminalConfirmed"])
                    self.assertEqual(cancelled["result"]["currentState"], "cancelled")
                    admitted = (await client.call_tool("submit_case", extra)).structured_content
                    self.assertTrue(admitted["ok"], admitted)
                    jobs.append(admitted["result"]["jobId"])
                    for index, job_id in enumerate(jobs[1:]):
                        if index % 16 == 0:
                            store.heartbeat(backend.runner.lease)
                        response = (await client.call_tool("cancel_job", {"jobId": job_id})).structured_content
                        self.assertTrue(response["result"]["terminalConfirmed"])
                    with store.connect() as db:
                        proof = {"jobs": db.execute("SELECT count(*) FROM jobs").fetchone()[0],
                                 "cancelled": db.execute("SELECT count(*) FROM jobs WHERE state='cancelled'").fetchone()[0],
                                 "attempts": db.execute("SELECT count(*) FROM attempts").fetchone()[0]}
                    self.assertEqual(proof, {"jobs": 129, "cancelled": 129, "attempts": 0})
                    (root / "capacity-db-proof.json").write_bytes(canonical(proof))
            try:
                anyio.run(exercise)
            finally:
                wire.save(tokens)

    def test_actual_live_native_disconnect_does_not_cancel_explicit_cancel_does(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            wire = Wire(root / "disconnect-cancel-wire.json")
            async def exercise(mode):
                async with official(wire, url, tokens["reader"], mode) as (reader, _):
                    async with official(wire, url, tokens["operator"], mode) as (producer, _):
                        data = change(scenario("extended"), durationS=60, stepS=.0005)
                        data.update(caseId=uid(), campaignId=campaign_id)
                        response = (await producer.call_tool("submit_case", {"campaignId": campaign_id,
                            "idempotencyKey": "disconnect-" + mode, "scenario": data})).structured_content
                        self.assertTrue(response["ok"], response)
                        job_id = response["result"]["jobId"]
                        identity = await observed_native(store, job_id)
                    after_close = (await reader.call_tool("get_job", {"jobId": job_id})).structured_content
                    self.assertTrue(after_close["ok"], after_close)
                    self.assertFalse(after_close["result"]["cancelRequested"])
                    self.assertEqual(after_close["result"]["executionStatus"], "running", after_close)
                    business_error(self, await reader.call_tool("cancel_job", {"jobId": job_id}), "auth_forbidden")
                    async with official(wire, url, tokens["operator"], mode) as (operator, _):
                        cancel = (await operator.call_tool("cancel_job", {"jobId": job_id})).structured_content
                        self.assertTrue(cancel["ok"], cancel)
                        terminal = await wait_job(operator, job_id)
                        self.assertEqual(terminal["executionStatus"], "cancelled", terminal)
                        self.assertTrue(terminal["cancelRequested"])
                        self.assertEqual(terminal["error"]["code"], "cancelled")
                        (root / ("disconnect-proof-" + mode + ".json")).write_bytes(canonical({
                            "actualProtocolMode": mode, "observedAlive": identity, "afterClientClose": after_close,
                            "cancelReply": cancel, "terminal": terminal}))
                        self.assertEqual(set(terminal["error"]), {"code", "message", "campaignId", "jobId", "stage", "simTimeS",
                            "retryable", "evidenceRefs", "details"})
                    (root / ("disconnect-proof-" + mode + ".json")).write_bytes(canonical({
                        "actualProtocolMode": mode, "observedAlive": identity, "afterClientClose": after_close,
                        "cancelReply": cancel, "terminal": terminal}))
            try:
                for mode in ("auto", "legacy"):
                    with self.subTest(mode=mode):
                        anyio.run(exercise, mode)
            finally:
                wire.save(tokens)


if __name__ == "__main__":
    unittest.main()
