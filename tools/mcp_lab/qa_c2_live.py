import argparse
import json
import sys
from pathlib import Path

from .candidate import ROOT
from .contracts import canonical
from .errors import LabError
from .examples_build import campaign
from .files import seal
from .qa import Evidence


def run(output: Path, phase: str) -> None:
    base = [sys.executable, '-m', 'tools.mcp_lab']
    evidence = Evidence(output / phase)
    if phase == 'prepare':
        config = campaign()
        config['liveEnabled'] = True
        config['schedule']['enabled'] = False
        for role in ('A', 'B'):
            config['models'][role].update(adapter='codex-exec', routeReceiptId=None)
        template = evidence.path / 'live-template.json'
        seal(template, canonical(config))
        evidence.run('create', base + ['campaign', 'create', '--from', str(template), '--name',
            'G004-C2 original-provider high A/B bounded N2/M1; assumed engineering exploration; unvalidated', '--json'], timeout_s=30)
        return
    created = json.loads((output / 'prepare/create.stdout').read_bytes())
    config = Path(created['campaignFile'])
    if not config.resolve().is_relative_to((ROOT / 'experiments/mcp-lab').resolve()):
        raise LabError('path_forbidden', 'live QA campaign escaped registered experiment root')
    if phase == 'preflight':
        evidence.run('preflight', base + ['preflight-models', '--campaign', str(config), '--json'], timeout_s=610)
    elif phase == 'batch':
        evidence.run('batch', base + ['run-batch', '--campaign', str(config), '--backend', 'live',
            '--max-cases', '2', '--max-batches', '1', '--json'], timeout_s=1810)
    elif phase == 'report':
        evidence.run('report', base + ['report', '--campaign', str(config), '--rebuild', '--json'], timeout_s=30)
        evidence.run('status', base + ['status', '--campaign', str(config), '--json'], timeout_s=30)
    else:
        raise LabError('config_invalid', 'unknown live QA phase')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--phase', choices=['prepare', 'preflight', 'batch', 'report'], required=True)
    args = parser.parse_args()
    run(args.output.resolve(), args.phase)
