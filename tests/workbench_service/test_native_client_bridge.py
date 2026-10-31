"""Task13 read-only template bridge, using the existing real HTTP/native fixture."""
from __future__ import annotations

import copy
from contextlib import closing
import sqlite3
import unittest

from tests.workbench_service.test_http_api import HttpTests
from tools.workbench_service.contracts import encoded, parse


class BridgeTests(HttpTests):
    def test_native_bridge_reads_frozen_template_without_launch_when_registered(self) -> None:
        # Given an authenticated real HTTP service with one frozen registration.
        config_id = self.run['identity']['configId']
        # When the public template is read and its caller IDs are replaced.
        template = self.request('GET', '/api/v1/templates/' + config_id)
        # Then the complete public template is unchanged, admits, and has no launch secrets.
        self.check(template, self.run, 'exact complete registered public run')
        self.check(parse(encoded(template)).kind.value, 'run', 'existing closed run schema')
        self.check('prepare' in template or 'binary' in template, False, 'no launcher-only fields')
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            self.check(db.execute('SELECT count(*) FROM application_jobs').fetchone()[0], 0, 'GET creates no jobs')
            self.check(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0, 'GET creates no batches')
        submitted = copy.deepcopy(template)
        submitted.update(requestId='bridge-real-run', idempotencyKey='bridge-real-run')
        job = self.request('POST', '/api/v1/runs', submitted)
        ready = self.wait(job['runId'], {'ready', 'unknown'})
        self.check(ready['state'], 'ready', 'returned template launches actual registered native worker')
        self.check(ready['status']['identity'], template['identity'], 'frozen identity preserved')
        self.command(ready, 'cancel', 1)

    def test_native_bridge_rejects_untrusted_selectors_when_reading(self) -> None:
        # Given an authenticated service with no submitted jobs.
        config_id = self.run['identity']['configId']
        # When unauthorized, unknown, escaped or modified requests reach real HTTP.
        self.request('GET', '/api/v1/templates/' + config_id, headers={'Authorization': 'Bearer bad'}, expected=401)
        self.request('GET', '/api/v1/templates/unknown', expected=404)
        self.request('GET', '/api/v1/templates/%2e%2e', expected=403)
        self.request('GET', '/api/v1/templates/' + config_id + '?path=private', expected=404)
        self.request('POST', '/api/v1/templates/' + config_id, {}, expected=404)
        template = self.request('GET', '/api/v1/templates/' + config_id)
        template['resources']['solverWallS'] += 1
        rejected = self.request('POST', '/api/v1/runs', template, expected=422)
        # Then the frozen admission gate still refuses a modified resource limit.
        self.check(rejected['error']['code'], 'HashMismatch', 'frozen resources unchanged')
        self.check(rejected['error']['pointer'], '/resources', 'exact frozen rejection')


def load_tests(loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None) -> unittest.TestSuite:
    """Run only bridge cases; the original seven HTTP scenarios have a separate bound run."""
    return unittest.TestSuite(BridgeTests(name) for name in (
        'test_native_bridge_reads_frozen_template_without_launch_when_registered',
        'test_native_bridge_rejects_untrusted_selectors_when_reading'))
