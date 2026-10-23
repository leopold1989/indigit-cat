import os
import unittest
from pathlib import Path

from batch_support import create
from cli_support import Commands
from support import workspace
from test_runner import change
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.runner import Runner
from tools.mcp_lab.runtime_store import job, release
from tools.mcp_lab.schema_build import CHECKS
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import uid
from dependencies import VEHICLE_CLI, requires


class RunnerRelativePathTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_relative_campaign_path_solver_writes_csv_and_exits_zero(self):
        commands = Commands(workspace(self))
        config, _ = create(commands)
        relative = os.path.relpath(Path(config).resolve(), Path.cwd())
        store = Store(Path(relative).parent / "state.sqlite")
        candidate = Candidate.capture()
        with store.connect() as db:
            campaign_id = db.execute('SELECT campaignId FROM campaigns').fetchone()[0]
        lease = store.acquire("solver", campaign_id, uid(), uid())
        runner = Runner(store, campaign_id, candidate, lease)
        data = scenario("legacy", "electric", None)
        data["campaignId"] = campaign_id
        data["caseId"] = uid()
        data["checks"] = list(CHECKS)
        change(data, durationS=.02)
        submitted = store.submit(campaign_id, uid(), parse(canonical(data), "scenario-1"))
        try:
            state = runner.run_next()
            saved = job(store, submitted.job_id)
            folder = store.path.parent / "cases" / data["caseId"] / saved["activeAttemptId"]
            details = (folder / "failure.json").read_text() if (folder / "failure.json").exists() else ""
            self.assertEqual(state, "succeeded", details)
            csv_path = folder / "trajectory.csv"
            self.assertTrue(csv_path.is_file())
            self.assertGreater(csv_path.stat().st_size, 0)
        finally:
            release(store, lease)


if __name__ == '__main__':
    unittest.main()
