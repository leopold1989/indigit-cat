# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Summarize all three completed invocations without overriding any failed receipt."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[2]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def collect(name: str) -> dict:
    directory = ROOT / name
    invocation = read_json(directory / 'invocation.json')
    result = read_json(directory / 'result.json')
    suite = ET.parse(ROOT / f'{name}.xml').getroot()
    cases = suite.findall('testcase')
    if len(cases) != 1:
        raise ValueError(f'{name}: expected exactly one test')
    case = cases[0]
    failure = case.find('failure')
    ctest_pass = (result['exit_code'] == 0 and failure is None
                  and case.find('error') is None and case.find('skipped') is None)
    rows = [json.loads(line) for line in (directory / 'environment.jsonl').read_text().splitlines()]
    utc_steps = [(datetime.fromisoformat(b['utc']) - datetime.fromisoformat(a['utc'])).total_seconds()
                 for a, b in zip(rows, rows[1:])]
    mono_steps = [b['elapsed_s'] - a['elapsed_s'] for a, b in zip(rows, rows[1:])]
    gaps = [{'from': a['utc'], 'to': b['utc'], 'utc_seconds': utc, 'monotonic_seconds': mono}
            for a, b, utc, mono in zip(rows, rows[1:], utc_steps, mono_steps) if utc - mono > 5]
    limits = [int(match.group(1)) for row in rows
              if (match := re.search(r'CPU_Speed_Limit\s*=\s*(\d+)', row['thermal']))]
    scheduler_limits = [int(match.group(1)) for row in rows
                        if (match := re.search(r'CPU_Scheduler_Limit\s*=\s*(\d+)', row['thermal']))]
    solver_rows = [process for row in rows for process in row['owned_processes']
                   if process[4].endswith(('vehicle_prototype_drive_tests', 'vehicle_component_suspension_tests'))]
    return {
        'invocation': name, 'test': case.attrib['name'], 'ctest_exit': result['exit_code'],
        'ctest_status': case.attrib.get('status'),
        'failure_message': failure.attrib.get('message') if failure is not None else None,
        'ctest_pass': ctest_pass, 'ctest_duration_s': float(case.attrib['time']),
        'monitor_duration_s': result['elapsed_s'],
        'utc_duration_s': (datetime.fromisoformat(result['finished']) - datetime.fromisoformat(invocation['started'])).total_seconds(),
        'started_utc': invocation['started'], 'finished_utc': result['finished'],
        'original_timeout_s': 7200,
        'within_original_ctest_gate': ctest_pass and float(case.attrib['time']) <= 7200,
        'stdout_prototype_pass_marker': 'PASS assumed_engineering_only=true' in (case.findtext('system-out') or ''),
        'environment': {
            'samples': len(rows), 'max_utc_sample_gap_s': max(utc_steps),
            'max_monotonic_sample_gap_s': max(mono_steps),
            'clock_discontinuities_over_5s': gaps,
            'clock_discontinuity_threshold_is_diagnostic_only': True,
            'cpu_speed_limit_min': min(limits) if limits else None,
            'cpu_speed_limit_max': max(limits) if limits else None,
            'samples_speed_limit_below_100': sum(value < 100 for value in limits),
            'scheduler_limit_min': min(scheduler_limits) if scheduler_limits else None,
            'samples_on_ac': sum("Now drawing from 'AC Power'" in row['battery'] for row in rows),
            'load_average_1m_min': min(row['load_average'][0] for row in rows),
            'load_average_1m_max': max(row['load_average'][0] for row in rows),
            'solver_rss_kib_max_sampled': max((int(row[3]) for row in solver_rows), default=None),
            'solver_cpu_percent_min_sampled': min((float(row[2]) for row in solver_rows), default=None),
            'solver_cpu_percent_max_sampled': max((float(row[2]) for row in solver_rows), default=None),
            'query_failures': {key: sum(row[key] != 0 for row in rows)
                               for key in ['thermal_exit', 'battery_exit', 'ps_exit']},
            'last_sample_to_finish_utc_s': (datetime.fromisoformat(result['finished']) - datetime.fromisoformat(rows[-1]['utc'])).total_seconds(),
            'actual_cpu_temperature_and_frequency': 'UNAVAILABLE',
        },
    }


def main() -> None:
    for name, expected in read_json(ROOT / 'long-preflight-identity.json')['files'].items():
        if sha(PROJECT / name) != expected['sha256']:
            raise ValueError(f'Frozen input changed: {name}')
    for name, expected in read_json(ROOT / 'build-identity.json')['files'].items():
        if name.startswith('build-reuse-baseline/') and sha(PROJECT / name) != expected['sha256']:
            raise ValueError(f'Baseline artifact changed: {name}')
    runs = [collect(name) for name in ['long-coupled', 'long-suspension', 'long-coupled-awake']]
    archive = PROJECT / 'build-reuse-candidate/Testing/Task13/ctest-sleep-interrupted-20261115'
    current = archive.with_name('ctest')
    comparisons = []
    old_names = {f.name for f in archive.glob('*.csv')}
    new_names = {f.name for f in current.glob('*.csv')}
    for name in sorted(old_names | new_names):
        old, new = archive / name, current / name
        present = old.is_file() and new.is_file()
        comparisons.append({'file': name, 'both_present': present,
                            'old_sha256': sha(old) if old.is_file() else None,
                            'new_sha256': sha(new) if new.is_file() else None,
                            'bytes_old': old.stat().st_size if old.is_file() else None,
                            'bytes_new': new.stat().st_size if new.is_file() else None,
                            'byte_equal': present and old.read_bytes() == new.read_bytes()})
    output = {'product_candidate': '30af133d36598204a535e615047005daf7a9c7d2',
              'science': 'EXCLUDED', 'frozen_inputs_unchanged': True, 'baseline_artifacts_unchanged': True, 'runs': runs,
              'latest_awake_runs_within_ctest_gate': all(run['within_original_ctest_gate'] for run in runs[1:]),
              'original_sleep_interrupted_failure_preserved': not runs[0]['ctest_pass'],
              'candidate_full_repeat_csv': comparisons,
              'candidate_full_repeat_all_csv_byte_equal': bool(comparisons) and all(row['byte_equal'] for row in comparisons),
              'latest_runs_no_observed_clock_discontinuity': all(not run['environment']['clock_discontinuities_over_5s'] for run in runs[1:]),
              'full_repeat_scope': 'candidate vs same candidate only; not baseline full-duration equivalence'}
    (ROOT / 'long-summary.json').write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({'runs': [(r['invocation'], r['ctest_exit'], r['ctest_duration_s']) for r in runs],
                      'latest_awake_gate': output['latest_awake_runs_within_ctest_gate'],
                      'repeat_csv_equal': output['candidate_full_repeat_all_csv_byte_equal']}))


if __name__ == '__main__':
    main()
