"""Reproduce regression failures on the immutable baseline without checkout/reset."""
import io
import gzip
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = 'b86f4ce'


def main():
    archive = subprocess.run(['git', '-c', 'safe.directory=' + ROOT.as_posix(),
        'archive', BASELINE, 'tools/mcp_lab'], cwd=ROOT, capture_output=True, check=True).stdout
    output = Path(__file__).parent / 'task006_evidence' / 'red-baseline-python312.txt.gz'
    with tempfile.TemporaryDirectory(prefix='task006-baseline-') as temporary:
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(temporary, filter='data')
        sys.path[:0] = [temporary, str(Path(__file__).parent), str(ROOT)]
        with gzip.open(output, 'wt', encoding='utf-8') as stream:
            stream.write('Baseline: ' + BASELINE + '\nPython: ' + sys.version + '\n')
            suite = unittest.defaultTestLoader.loadTestsFromNames([
                'test_task006_guard', 'test_task006_schedule', 'test_task006_work', 'test_task006_dynamic'])
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        print('baseline', BASELINE, 'tests', result.testsRun,
              'failures', len(result.failures), 'errors', len(result.errors))
        return int(not result.wasSuccessful())


if __name__ == '__main__':
    raise SystemExit(main())
