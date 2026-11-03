# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B native_ui_download_audit_pure.py ROOT CORRECTION_DIR
"""Execute the frozen native_ui download-audit statements against isolated pure fixtures."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest

ROOT, CORRECTION = (Path(v).resolve() for v in sys.argv[1:])
OUT = CORRECTION / 'pure-v2'
SOURCE = CORRECTION / 'candidate/tools/three_qa_native_ui.py'
raw_source = SOURCE.read_bytes()
tree = ast.parse(raw_source)
audit = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'audit')
public = next(n for n in audit.body if isinstance(n, ast.With))
branch = next(n for n in public.body if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == 'task15')
start = next(i for i, n in enumerate(branch.body) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'downloads_path')
statements = copy.deepcopy(branch.body[start:])
function = ast.FunctionDef(name='actual_download_audit_component', args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=k) for k in ('db', 'store', 'output', 'check')], kwonlyargs=[], kw_defaults=[], defaults=[]), body=statements, decorator_list=[])
module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
namespace = {'json': json, 'Path': Path, 'digest': lambda b: hashlib.sha256(b).hexdigest()}
exec(compile(module, str(SOURCE), 'exec'), namespace)
component = namespace['actual_download_audit_component']
OBSERVATIONS = []


class NativeDownloadAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix='download-audit-pure-', dir=OUT)
        self.directory = Path(self.temp.name).resolve()
        assert self.directory.is_relative_to(OUT.resolve())
        self.addCleanup(self.temp.cleanup)
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE recording_exports(run TEXT,id TEXT,receipt BLOB)')
        self.db.execute('CREATE TABLE recording_export_intents(id TEXT,boundary BLOB)')
        self.downloads = []
        for i in range(3):
            run, export_id = 'pure_run_' + str(i), 'pure_export_' + str(i)
            native = self.directory / run / 'recording-v2/exports' / export_id
            native.mkdir(parents=True)
            csv, manifest, boundary = b'time,speed\n0,1\n1,2\n', b'{"fixture":"native manifest bytes"}\n', ('boundary' + str(i)).encode()
            digest = lambda b: hashlib.sha256(b).hexdigest()
            original_receipt = {'runId': run, 'generation': 1, 'sideId': 'A', 'journalSha256': 'a' * 64, 'boundarySha256': digest(boundary), 'completeness': 'partial' if i == 0 else 'complete', 'rows': 2}
            payloads = {'csv': csv, 'manifest': manifest, 'receipt': (json.dumps(original_receipt) + '\n').encode()}
            names = {'csv': 'A.csv', 'manifest': 'A.csv.manifest.json', 'receipt': 'export-receipt.json'}
            (native / 'manifest.native-source').write_bytes(manifest)
            receipt = dict(original_receipt, exportId=export_id, acceptedStep=1, artifacts=[])
            files = []
            for kind, payload in payloads.items():
                (native / names[kind]).write_bytes(payload)
                saved, independent = self.directory / (str(i) + '-' + kind + '.saved'), self.directory / (str(i) + '-' + kind + '.api')
                saved.write_bytes(payload)
                independent.write_bytes(payload)
                descriptor = {'artifactId': export_id + '_' + kind, 'sha256': digest(payload), 'bytes': len(payload), 'mediaType': 'text/csv' if kind == 'csv' else 'application/json'}
                receipt['artifacts'].append(descriptor)
                guid = str(i) + '-' + kind
                files.append({'descriptor': descriptor, 'savedPath': str(saved), 'independentPath': str(independent), 'savedSha256': digest(payload), 'savedBytes': len(payload), 'browserEvent': {'guid': guid}, 'progress': {'guid': guid, 'state': 'completed'}})
            self.downloads.append({'receipt': receipt, 'files': files})
            self.db.execute('INSERT INTO recording_exports VALUES(?,?,?)', (run, export_id, json.dumps(receipt)))
            self.db.execute('INSERT INTO recording_export_intents VALUES(?,?)', (export_id, boundary))

    def run_component(self) -> None:
        (self.directory / 'downloads.json').write_text(json.dumps(self.downloads), encoding='utf-8')
        checks = []
        def check(name, observed, expected):
            self.assertEqual(observed, expected)
            checks.append(name)
        component(self.db, self.directory, self.directory / 'audit.json', check)
        OBSERVATIONS.append({'scenario': self.id(), 'assertions': len(checks), 'fixtureExports': 3, 'fixtureFiles': 9, 'outcome': 'accepted pure audit component'})

    def reject(self) -> None:
        with self.assertRaises(AssertionError):
            self.run_component()
        OBSERVATIONS.append({'scenario': self.id(), 'outcome': 'rejected corrupted pure fixture'})

    def test_all_three_file_types_per_three_exports_are_checked(self) -> None:
        self.run_component()

    def test_changed_saved_csv_is_rejected(self) -> None:
        Path(self.downloads[0]['files'][0]['savedPath']).write_bytes(b'changed')
        self.reject()

    def test_changed_independent_manifest_bytes_are_rejected(self) -> None:
        Path(self.downloads[0]['files'][1]['independentPath']).write_bytes(b'changed')
        self.reject()

    def test_changed_native_receipt_scope_is_rejected(self) -> None:
        receipt = self.downloads[0]['receipt']
        target = self.directory / receipt['runId'] / 'recording-v2/exports' / receipt['exportId'] / 'export-receipt.json'
        value = json.loads(target.read_bytes())
        value['journalSha256'] = 'b' * 64
        target.write_text(json.dumps(value), encoding='utf-8')
        self.reject()

    def test_duplicate_download_guid_is_rejected(self) -> None:
        self.downloads[1]['files'][0]['browserEvent']['guid'] = self.downloads[0]['files'][0]['browserEvent']['guid']
        self.reject()

    def test_canceled_download_is_rejected(self) -> None:
        self.downloads[0]['files'][0]['progress']['state'] = 'canceled'
        self.reject()

    def test_missing_one_file_is_rejected(self) -> None:
        self.downloads[0]['files'].pop()
        self.reject()

    def test_missing_csv_type_is_rejected(self) -> None:
        self.downloads[0]['files'][0]['descriptor']['artifactId'] = 'pure_export_0_manifest'
        self.reject()

    def test_changed_native_manifest_source_is_rejected(self) -> None:
        receipt = self.downloads[0]['receipt']
        target = self.directory / receipt['runId'] / 'recording-v2/exports' / receipt['exportId'] / 'manifest.native-source'
        target.write_bytes(b'changed')
        self.reject()


result = unittest.TextTestRunner(verbosity=2, failfast=True).run(unittest.defaultTestLoader.loadTestsFromTestCase(NativeDownloadAuditTests))
proof = {'scope': 'Actual frozen native_ui download-audit statement component in isolated stdlib fixtures; not full native/UI acceptance',
    'source': str(SOURCE), 'sourceSha256': hashlib.sha256(raw_source).hexdigest(), 'sourceStatementLines': [statements[0].lineno, statements[-1].end_lineno],
    'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped),
    'passed': result.wasSuccessful(), 'observations': OBSERVATIONS, 'runtimeLaunches': 0}
(OUT / 'NATIVE_UI_DOWNLOAD_AUDIT_PURE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
raise SystemExit(0 if result.wasSuccessful() else 1)
