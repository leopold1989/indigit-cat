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
from tools.mcp_lab import prototype_study
from tools.mcp_lab.json_types import JsonObject


def scenario(campaign_id: str, study: str = "study-small.json") -> JsonObject:
    path = prototype_study.backend.CONFIG_ROOT / study
    return {
        "schemaVersion": prototype_study.STUDY_SCENARIO_KIND,
        "campaignId": campaign_id,
        "caseId": str(uuid4()),
        "purpose": "task20 study through real MCP HTTP",
        "study": study,
        "studySha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "checks": list(prototype_study.STUDY_CHECKS),
    }


class PrototypeStudyHttpTests(unittest.TestCase):
    def test_submit_study_download_artifacts_and_replay(self):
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
                        capabilities = (
                            await client.call_tool("capabilities")
                        ).structured_content
                        self.assertTrue(capabilities["ok"], capabilities)
                        self.assertTrue(
                            capabilities["result"]["prototype"]["study"]["available"]
                        )
                        args = {
                            "campaignId": service["campaignId"],
                            "idempotencyKey": "prototype-study-live-1",
                            "scenario": scenario(service["campaignId"]),
                        }
                        submitted = (
                            await client.call_tool("submit_case", args)
                        ).structured_content
                        self.assertTrue(submitted["ok"], submitted)
                        job_id = submitted["result"]["jobId"]
                        status = await wait_job(client, job_id, timeout_s=60)
                        self.assertEqual(status["executionStatus"], "succeeded", status)
                        self.assertEqual(status["recordingStatus"], "complete")
                        self.assertEqual(status["scientificStatus"], "unvalidated")
                        self.assertEqual(len(status["qualityResults"]), 3)
                        with service["store"].connect() as db:
                            rows = db.execute(
                                "SELECT relativeName, sha256, bytes FROM artifacts "
                                "WHERE ownerId=? ORDER BY relativeName",
                                (status["attemptId"],),
                            ).fetchall()
                        names = {row["relativeName"] for row in rows}
                        expected = {
                            "study/study-index.csv",
                            "study/study.manifest.json",
                            "study/case-0000.csv",
                            "study/case-0000.csv.manifest.json",
                            "study/case-0000.prototype.json",
                            "study/case-0001.csv",
                            "study/case-0001.csv.manifest.json",
                            "study/case-0001.prototype.json",
                        }
                        self.assertTrue(expected <= names, names)
                        index_row = next(
                            row for row in rows
                            if row["relativeName"] == "study/study-index.csv"
                        )
                        index_artifact_id = next(
                            artifact_id
                            for artifact_id, record in zip(
                                status["artifactIds"],
                                self._artifact_order(service["store"], status["attemptId"]),
                            )
                            if record["relativeName"] == "study/study-index.csv"
                        )
                        download = await download_artifact(
                            client, job_id, index_artifact_id)
                        self.assertEqual(
                            download["sha256"], index_row["sha256"])
                        self.assertEqual(download["bytes"], index_row["bytes"])
                        duplicate = (
                            await client.call_tool("submit_case", args)
                        ).structured_content
                        self.assertTrue(duplicate["result"]["deduplicated"])
                        self.assertEqual(duplicate["result"]["jobId"], job_id)
                        invalid = scenario(service["campaignId"])
                        invalid["study"] = "../study-small.json"
                        rejected = (
                            await client.call_tool("submit_case", {
                                "campaignId": service["campaignId"],
                                "idempotencyKey": "study-path-reject",
                                "scenario": invalid,
                            })
                        ).structured_content
                        self.assertFalse(rejected["ok"])
                        self.assertEqual(
                            rejected["error"]["code"], "path_forbidden")
                        replay = (
                            await client.call_tool("replay_case", {
                                "jobId": job_id,
                                "idempotencyKey": "prototype-study-replay-1",
                            })
                        ).structured_content
                        self.assertTrue(replay["ok"], replay)
                        replay_id = replay["result"]["jobId"]
                        replay_status = await wait_job(
                            client, replay_id, timeout_s=60)
                        self.assertEqual(
                            replay_status["executionStatus"], "succeeded")
                        replay_job = self._job(service["store"], replay_id)
                        replay_record = json.loads(
                            (
                                service["root"]
                                / "cases"
                                / replay_job["caseId"]
                                / replay_job["activeAttemptId"]
                                / "replay-result.json"
                            ).read_bytes()
                        )
                        self.assertEqual(
                            len(replay_record["caseReplays"]), 2)
                        self.assertEqual(
                            {item["nativeExitCode"] for item in replay_record["caseReplays"]},
                            {0},
                        )
                        receipt.update({
                            "campaignId": service["campaignId"],
                            "jobId": job_id,
                            "terminalState": status["executionStatus"],
                            "artifactCount": len(rows),
                            "artifactNames": sorted(names),
                            "downloadedIndex": download,
                            "replayJobId": replay_id,
                            "replayTerminalState": replay_status["executionStatus"],
                            "caseReplayCount": len(replay_record["caseReplays"]),
                            "scientificStatus": status["scientificStatus"],
                            "scientificAcceptance": "EXCLUDED",
                        })
            anyio.run(exercise)
        if qa_root:
            receipt["cleanup"] = json.loads(
                (directory / "service" / "http-cleanup.json").read_text())
            (directory / "study-http.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n")

    @staticmethod
    def _job(store, job_id: str):
        with store.connect() as db:
            return dict(db.execute(
                "SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone())

    @staticmethod
    def _artifact_order(store, attempt_id: str):
        with store.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT artifactId, relativeName FROM artifacts "
                "WHERE ownerId=? ORDER BY rowid",
                (attempt_id,),
            )]


if __name__ == "__main__":
    unittest.main()
