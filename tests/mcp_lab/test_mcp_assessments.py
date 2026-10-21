import copy
import hashlib
import json
import unittest

import anyio

from tcp_support import tcp_service
from tcp_wire import Wire, business_error, official
from test_mcp import wait_job
from test_runner import change
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.store_types import uid


class AssessmentTcpTests(unittest.TestCase):
    def test_real_assessment_sealed_job_association_and_rejections(self):
        with tcp_service(self) as (root, store, campaign_id, backend, url, tokens):
            wire = Wire(root / "assessment-wire.json")
            async def exercise():
                async with official(wire, url, tokens["operator"]) as (operator, _):
                    data = change(scenario(), durationS=.02)
                    data.update(caseId=uid(), campaignId=campaign_id)
                    submitted = (await operator.call_tool("submit_case", {"campaignId": campaign_id,
                        "idempotencyKey": "assessment-case", "scenario": data})).structured_content
                    self.assertTrue(submitted["ok"], submitted)
                    job_id = submitted["result"]["jobId"]
                    status = await wait_job(operator, job_id)
                    self.assertEqual(status["executionStatus"], "succeeded", status)
                with store.connect() as db:
                    artifact = dict(db.execute("SELECT * FROM artifacts WHERE kind='trajectory.csv'").fetchone())
                body = {"schemaVersion": "assessment-1", "campaignId": campaign_id, "batchNo": 1, "role": "A",
                    "stage": "assessment", "inputBundleHash": hashlib.sha256(canonical([{"jobId": job_id, "artifact": artifact["sha256"]}])).hexdigest(),
                    "findings": [{"caseId": data["caseId"], "checkId": "record.integrity",
                        "claim": "Synthetic engineering fixture only; sealed source observed", "artifactRefs":
                        [{"artifactId": artifact["artifactId"], "sha256": artifact["sha256"]}], "disposition": "agree"}],
                    "disagreements": [], "nextSuggestions": []}
                args = {"jobId": job_id, "role": "A", "assessment": body}
                async with official(wire, url, tokens["A"]) as (a, _), official(wire, url, tokens["B"]) as (b, _):
                    accepted = await a.call_tool("submit_assessment", args)
                    self.assertFalse(accepted.is_error, accepted)
                    first = accepted.structured_content
                    self.assertTrue(first["ok"])
                    same = (await a.call_tool("submit_assessment", args)).structured_content
                    self.assertTrue(same["result"]["deduplicated"])
                    self.assertEqual(first["result"]["assessmentId"], same["result"]["assessmentId"])
                    business_error(self, await b.call_tool("submit_assessment", args), "auth_forbidden")
                    mutations = [("schema_invalid", lambda x: x["assessment"].update(jobId=job_id)),
                        ("schema_invalid", lambda x: x["assessment"]["findings"][0].update(unknown=True)),
                        ("auth_forbidden", lambda x: x["assessment"].update(role="B")),
                        ("artifact_corrupt", lambda x: x["assessment"]["findings"][0]["artifactRefs"][0].update(sha256="0" * 64)),
                        ("artifact_corrupt", lambda x: x["assessment"]["findings"][0].update(caseId=uid())),
                        ("idempotency_conflict", lambda x: x["assessment"].update(nextSuggestions=["different content"]))]
                    for expected, mutate in mutations:
                        altered = copy.deepcopy(args)
                        mutate(altered)
                        business_error(self, await a.call_tool("submit_assessment", altered), expected)
                    with self.subTest(boundary="unknown job discloses no existence"):
                        business_error(self, await a.call_tool("get_job", {"jobId": uid()}), "auth_forbidden")
                with store.connect() as db:
                    rows = [dict(row) for row in db.execute("SELECT * FROM assessments")]
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]["jobId"], job_id)
                    self.assertEqual(rows[0]["bodyHash"], hashlib.sha256(canonical(body)).hexdigest())
                    stored_artifact = dict(db.execute("SELECT * FROM artifacts WHERE artifactId=?", (rows[0]["bodyArtifactId"],)).fetchone())
                    current = dict(db.execute("SELECT * FROM jobs WHERE jobId=?", (job_id,)).fetchone())
                folder = root / "cases" / current["caseId"] / current["activeAttemptId"]
                raw = (folder / stored_artifact["relativeName"]).read_bytes()
                self.assertEqual(raw, canonical(body))
                self.assertNotIn("jobId", json.loads(raw))
                (root / "assessment-db-proof.json").write_bytes(canonical({"rows": rows, "artifact": stored_artifact,
                    "sealedBodySha256": hashlib.sha256(raw).hexdigest(), "bodyHasJobId": False}))
                preserved = folder / "trajectory.csv.preserved"
                (folder / "trajectory.csv").rename(preserved)
                (folder / "trajectory.csv").write_bytes(b"controlled corrupt artifact; original preserved")
                altered = copy.deepcopy(args)
                altered["assessment"]["batchNo"] = 2
                async with official(wire, url, tokens["A"]) as (a, _):
                    business_error(self, await a.call_tool("submit_assessment", altered), "artifact_corrupt")
                with store.connect() as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM assessments").fetchone()[0], 1)
            try:
                anyio.run(exercise)
            finally:
                wire.save(tokens)


if __name__ == "__main__":
    unittest.main()
