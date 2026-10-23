import json
import unittest

from support import workspace
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.examples_build import campaign, scenario
from tools.mcp_lab.runner import Runner
from tools.mcp_lab.runtime_store import job, release
from tools.mcp_lab.schema_build import CHECKS
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import uid
from dependencies import VEHICLE_CLI, requires


def change(data, **values):
    for name, value in values.items():
        parameter = data["parameters"][name]
        parameter.update(value=value, range=[value, value])
        parameter["sensitivity"]["levels"] = [value]
    return data


@requires(VEHICLE_CLI)
def runtime(testcase):
    root = workspace(testcase)
    store = Store(root / "state.sqlite")
    store.migrate()
    candidate = Candidate.capture()
    config = campaign()
    config["candidateId"] = candidate.digest
    store.create_campaign(parse(canonical(config), "campaign-1"))
    lease = store.acquire("solver", config["campaignId"], uid(), uid())
    return root, store, config["campaignId"], Runner(store, config["campaignId"], candidate, lease)


class RunnerTests(unittest.TestCase):
    def test_real_native_all_modes_replay_and_cleanup(self):
        root, store, campaign_id, runner = runtime(self)
        for mode, power, template in (("legacy", "electric", None), ("legacy", "combustion", None),
                                      ("extended", "electric", None), ("extended", "combustion", None),
                                      ("dynamic", "combustion", "d1"), ("dynamic", "combustion", "d2")):
            with self.subTest(mode=mode, power=power, template=template):
                data = scenario(mode, power, template)
                data["caseId"] = uid()
                data["checks"] = list(CHECKS)
                if mode != "dynamic":
                    change(data, durationS=.02)
                submitted = store.submit(campaign_id, uid(), parse(canonical(data), "scenario-1"))
                state = runner.run_next()
                saved = job(store, submitted.job_id)
                folder = root / "cases" / data["caseId"] / saved["activeAttemptId"]
                details = (folder / "failure.json").read_text() if (folder / "failure.json").exists() else ""
                self.assertEqual(state, "succeeded", details)
                record = json.loads((folder / "record.json").read_bytes())
                failures = [check for check in record["qualityResults"] if check["status"] == "failed"]
                self.assertEqual(failures, [])
                for phase in ("solve", "replay"):
                    receipt = json.loads((folder / f"{phase}.process.json").read_bytes())
                    self.assertTrue(receipt["assignedBeforeResume"])
                    self.assertEqual(receipt["activeAfterCleanup"], 0)
                    self.assertTrue(receipt["rootExitConfirmed"])
        release(store, runner.lease)


if __name__ == "__main__":
    unittest.main()
