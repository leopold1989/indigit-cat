import hashlib
import json
import os
import time
import unittest
from uuid import uuid4

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from prototype_http_client import wait_job
from prototype_http_service import CLI, live_service
from prototype_http_worker_types import WorkerLimits
from support import workspace
from tools.mcp_lab import prototype_study
from tools.mcp_lab.json_types import JsonObject


def scenario(campaign_id: str, study: str = "study-cancel.json") -> JsonObject:
    path = prototype_study.backend.CONFIG_ROOT / study
    return {
        "schemaVersion": prototype_study.STUDY_SCENARIO_KIND,
        "campaignId": campaign_id,
        "caseId": str(uuid4()),
        "purpose": "bounded prototype study lifecycle",
        "study": study,
        "studySha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "checks": list(prototype_study.STUDY_CHECKS),
    }


def wait_process(store, job_id: str, timeout_s: float = 15) -> JsonObject:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with store.connect() as db:
            row = db.execute(
                "SELECT a.* FROM attempts a JOIN jobs j "
                "ON j.activeAttemptId=a.attemptId "
                "WHERE j.jobId=? AND a.pid IS NOT NULL",
                (job_id,),
            ).fetchone()
        if row is not None:
            return dict(row)
        time.sleep(.005)
    raise AssertionError("prototype study process was not observed active")


def process_receipt(service, job_id: str, label: str) -> JsonObject:
    with service["store"].connect() as db:
        job = db.execute(
            "SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone()
        attempt = db.execute(
            "SELECT * FROM attempts WHERE attemptId=?",
            (job["activeAttemptId"],),
        ).fetchone()
    folder = (
        service["root"]
        / "cases"
        / job["caseId"]
        / attempt["attemptId"]
    )
    return json.loads((folder / f"{label}.process.json").read_bytes())


async def submit(client: Client, campaign_id: str, key: str) -> str:
    result = (await client.call_tool("submit_case", {
        "campaignId": campaign_id,
        "idempotencyKey": key,
        "scenario": scenario(campaign_id),
    })).structured_content
    assert result["ok"], result
    return result["result"]["jobId"]


class PrototypeStudyLifecycleTests(unittest.TestCase):
    def test_cancel_is_idempotent_and_cancelled_study_rejects_resume(self):
        if not CLI.is_file():
            self.skipTest("macOS vehicle_cli is not built")
        qa_root = os.environ.get("MCP_LAB_QA")
        directory = workspace(self)
        receipt = {}
        with live_service(directory / "service") as service:
            async def exercise():
                headers = {
                    "Authorization": "Bearer " + service["tokens"]["operator"],
                }
                async with httpx2.AsyncClient(
                    headers=headers,
                    trust_env=False,
                ) as http:
                    async with Client(
                        streamable_http_client(service["url"], http_client=http),
                        mode="legacy",
                    ) as client:
                        job_id = await submit(
                            client, service["campaignId"], "study-cancel")
                        wait_process(service["store"], job_id)
                        first = (await client.call_tool(
                            "cancel_job", {"jobId": job_id})).structured_content
                        self.assertTrue(first["ok"], first)
                        self.assertEqual(first["result"]["currentState"], "running")
                        terminal = await wait_job(client, job_id)
                        self.assertEqual(terminal["executionStatus"], "cancelled")
                        self.assertEqual(terminal["error"]["code"], "cancelled")
                        repeated = (await client.call_tool(
                            "cancel_job", {"jobId": job_id})).structured_content
                        self.assertEqual(
                            repeated["result"]["requestId"],
                            first["result"]["requestId"],
                        )
                        self.assertTrue(repeated["result"]["terminalConfirmed"])
                        resume = await client.call_tool(
                            "resume_job", {"jobId": job_id})
                        self.assertTrue(resume.is_error)
                        self.assertEqual(
                            resume.structured_content["error"]["code"],
                            "config_invalid",
                        )
                        study_process = process_receipt(
                            service, job_id, "study")
                        self.assertEqual(
                            study_process["terminationReason"], "cancelled")
                        self.assertEqual(
                            study_process["activeAfterCleanup"], 0)
                        receipt.update({
                            "jobId": job_id,
                            "firstCancel": first["result"],
                            "terminalState": terminal["executionStatus"],
                            "repeatedCancel": repeated["result"],
                            "resumeError": resume.structured_content["error"]["code"],
                            "processReceipt": study_process,
                            "scientificAcceptance": "EXCLUDED",
                        })
            anyio.run(exercise)
        if qa_root:
            receipt["cleanup"] = json.loads(
                (directory / "service" / "http-cleanup.json").read_text())
            (directory / "study-cancel.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n")

    def test_interrupted_study_resumes_in_place_and_repeats_idempotently(self):
        if not CLI.is_file():
            self.skipTest("macOS vehicle_cli is not built")
        qa_root = os.environ.get("MCP_LAB_QA")
        directory = workspace(self)
        receipt = {}
        with live_service(directory / "service") as service:
            async def exercise():
                headers = {
                    "Authorization": "Bearer " + service["tokens"]["operator"],
                }
                async with httpx2.AsyncClient(
                    headers=headers,
                    trust_env=False,
                ) as http:
                    async with Client(
                        streamable_http_client(service["url"], http_client=http),
                        mode="legacy",
                    ) as client:
                        job_id = await submit(
                            client, service["campaignId"], "study-resume")
                        wait_process(service["store"], job_id)
                        service["worker"].interrupt_active()
                        interrupted = await wait_job(client, job_id)
                        self.assertEqual(
                            interrupted["executionStatus"], "interrupted")
                        self.assertEqual(
                            interrupted["error"]["code"], "interrupted")
                        resumed = (await client.call_tool(
                            "resume_job", {"jobId": job_id})).structured_content
                        self.assertTrue(resumed["ok"], resumed)
                        self.assertFalse(resumed["result"]["deduplicated"])
                        terminal = await wait_job(client, job_id, timeout_s=60)
                        self.assertEqual(terminal["executionStatus"], "succeeded")
                        repeated = (await client.call_tool(
                            "resume_job", {"jobId": job_id})).structured_content
                        self.assertTrue(repeated["ok"], repeated)
                        self.assertTrue(repeated["result"]["deduplicated"])
                        with service["store"].connect() as db:
                            attempts = db.execute(
                                "SELECT state FROM attempts WHERE jobId=? "
                                "ORDER BY ordinal",
                                (job_id,),
                            ).fetchall()
                        self.assertEqual(
                            [row["state"] for row in attempts],
                            ["interrupted", "succeeded"],
                        )
                        receipt.update({
                            "jobId": job_id,
                            "interruptedState": interrupted["executionStatus"],
                            "resumeReply": resumed["result"],
                            "terminalState": terminal["executionStatus"],
                            "repeatedResume": repeated["result"],
                            "attemptStates": [row["state"] for row in attempts],
                            "scientificStatus": terminal["scientificStatus"],
                            "scientificAcceptance": "EXCLUDED",
                        })
            anyio.run(exercise)
        if qa_root:
            receipt["cleanup"] = json.loads(
                (directory / "service" / "http-cleanup.json").read_text())
            (directory / "study-resume.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n")

    def test_study_deadline_kills_its_process_group(self):
        if not CLI.is_file():
            self.skipTest("macOS vehicle_cli is not built")
        qa_root = os.environ.get("MCP_LAB_QA")
        directory = workspace(self)
        receipt = {}
        limits = WorkerLimits(
            process_timeout_s=.05,
            cancel_grace_s=.2,
            poll_s=.005,
        )
        with live_service(directory / "service", limits) as service:
            async def exercise():
                headers = {
                    "Authorization": "Bearer " + service["tokens"]["operator"],
                }
                async with httpx2.AsyncClient(
                    headers=headers,
                    trust_env=False,
                ) as http:
                    async with Client(
                        streamable_http_client(service["url"], http_client=http),
                        mode="legacy",
                    ) as client:
                        job_id = await submit(
                            client, service["campaignId"], "study-timeout")
                        terminal = await wait_job(client, job_id)
                        self.assertEqual(terminal["executionStatus"], "failed")
                        self.assertEqual(
                            terminal["error"]["code"], "deadline_exceeded")
                        study_process = process_receipt(
                            service, job_id, "study")
                        self.assertEqual(
                            study_process["terminationReason"],
                            "deadline_exceeded",
                        )
                        self.assertTrue(study_process["rootExitConfirmed"])
                        self.assertFalse(study_process["processGroupActive"])
                        self.assertEqual(
                            study_process["activeAfterCleanup"], 0)
                        receipt.update({
                            "jobId": job_id,
                            "terminalState": terminal["executionStatus"],
                            "error": terminal["error"],
                            "processReceipt": study_process,
                            "scientificAcceptance": "EXCLUDED",
                        })
            anyio.run(exercise)
        if qa_root:
            receipt["cleanup"] = json.loads(
                (directory / "service" / "http-cleanup.json").read_text())
            (directory / "study-timeout.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    unittest.main()
