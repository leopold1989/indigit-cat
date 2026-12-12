"""Contract tests; fixtures alone are writable, checker must leave them unchanged."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/check_code_index.py'
DOMAINS = ('仿真核心', '应用层', '适配器', '界面', '数据处理', '测试')
PREFIXES = ('CORE', 'APP', 'ADAPTER', 'UI', 'DATA', 'TEST')


def document():
    text = '# Code index\n\n<a id="top"></a>\n\n[home](#top)\n'
    for domain, prefix in zip(DOMAINS, PREFIXES):
        text += f'\n## {domain}\n\n### {prefix}01 Module\n'
        for key, value in (
            ('领域', domain), ('状态', '已实现'), ('职责', 'Fixture scope'),
            ('文件', '[source](source.py)'), ('入口', '`main` [definition](source.py)'),
            ('测试', '缺失：fixture has no test'), ('执行', '未提供：read only'),
            ('前提', 'Python standard library'), ('依据', '[source](source.py)'),
            ('核对版本', '57de3ecedf66a86b331868b6159a65a25f015322')):
            text += f'- {key}：{value}\n'
    return text


class CodeIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'tools').mkdir()
        shutil.copyfile(SCRIPT, self.root / 'tools/check_code_index.py')
        (self.root / 'source.py').write_text('def main(): pass\n', encoding='utf-8')
        self.index = self.root / 'index.md'

    def run_index(self, content, expected=1, args=None, cwd=None):
        self.index.write_text(content, encoding='utf-8')
        before = {p.relative_to(self.root): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.root.rglob('*') if p.is_file()}
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(self.root / 'tools/check_code_index.py'),
                                 *(args if args is not None else ['--index', str(self.index)])],
                                cwd=cwd or self.root, capture_output=True, text=True, encoding='utf-8')
        after = {p.relative_to(self.root): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before, after, 'checker wrote fixture files')
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def test_valid_explicit_missing_test(self):
        result = self.run_index(document(), 0)
        self.assertEqual(result.stdout, 'entries=6; coverage=' + ', '.join(f'{d}:1' for d in DOMAINS)
                         + '\nerrors=0; external=0\n')
        self.assertEqual(result.stderr, '')

    def run_json(self, content, expected=0):
        result = self.run_index(content, expected, ['--json', '--index', str(self.index)])
        self.assertEqual(result.stderr, '')
        return result, json.loads(result.stdout)

    def test_json_schema_fields_and_determinism(self):
        content = document() + '\n[z](https://example.test/z) [a](mailto:a@example.test) [z](https://example.test/z)\n'
        first, report = self.run_json(content)
        second, _ = self.run_json(content)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(set(report), {'schemaVersion', 'entries', 'counts', 'errors', 'externalTargets'})
        self.assertEqual(report['schemaVersion'], 1)
        self.assertEqual(report['counts'], {'entries': 6, 'domains': dict.fromkeys(DOMAINS, 1),
                                           'errors': 0, 'externalTargets': 2})
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['externalTargets'], ['https://example.test/z', 'mailto:a@example.test'])
        entry = report['entries'][0]
        self.assertEqual(set(entry), {'id', 'title', 'domain', 'fields', 'paths'})
        self.assertEqual((entry['id'], entry['title'], entry['domain']), ('CORE01', 'Module', DOMAINS[0]))
        self.assertEqual(entry['fields'], {
            '领域': DOMAINS[0], '状态': '已实现', '职责': 'Fixture scope',
            '文件': '[source](source.py)', '入口': '`main` [definition](source.py)',
            '测试': '缺失：fixture has no test', '执行': '未提供：read only',
            '前提': 'Python standard library', '依据': '[source](source.py)',
            '核对版本': '57de3ecedf66a86b331868b6159a65a25f015322',
        })
        self.assertEqual(entry['paths'], {'files': [{'path': 'source.py', 'fragment': ''}],
                                         'entryPoints': [{'path': 'source.py', 'fragment': ''}], 'tests': []})

    def test_json_unicode_normalized_paths_and_anchors(self):
        (self.root / '中文 file%.md').write_text('<a id="entry"></a>\n', encoding='utf-8')
        (self.root / 'docs').mkdir()
        self.index = self.root / 'docs/index.md'
        content = document().replace('Module', '模块 with spaces').replace('(source.py)', '(<../中文%20file%25.md#entry>)')
        content = content.replace('缺失：fixture has no test', '[test](<../中文%20file%25.md#entry>)')
        _, report = self.run_json(content)
        for entry in report['entries']:
            self.assertEqual(entry['title'], '模块 with spaces')
            for paths in entry['paths'].values():
                self.assertEqual(paths, [{'path': '中文 file%.md', 'fragment': 'entry'}])

    def test_json_invalid_content_keeps_diagnostics_and_safe_paths(self):
        for old, new in (
            ('- 职责：Fixture scope\n', ''), ('## 测试', '## Other'),
            ('TEST01 Module', 'CORE01 Duplicate'), ('(#top)', '(#absent)'),
            ('(source.py)', '(../outside.py)'), ('(source.py)', '(C:/outside.py)'),
            ('(source.py)', '(source.py?query=1)'), ('(source.py)', '(source%ZZ.py)'),
            ('(source.py)', '(Source.py)'), ('(source.py)', '(tools/)'),
            ('(source.py)', '(https://example.test/x)'),
        ):
            with self.subTest(new=new):
                content = document().replace(old, new)
                human = self.run_index(content)
                _, report = self.run_json(content, 1)
                self.assertEqual(report['errors'], human.stdout.splitlines()[:report['counts']['errors']])
                self.assertGreater(report['counts']['errors'], 0)
                if old == '(source.py)':
                    for entry in report['entries']:
                        self.assertEqual(entry['paths'], {'files': [], 'entryPoints': [], 'tests': []})
                if new == '':
                    self.assertIsNone(report['entries'][0]['fields']['职责'])

    def test_json_empty_index(self):
        _, report = self.run_json('# Empty\n' + '\n'.join('## ' + d for d in DOMAINS), 1)
        self.assertEqual(report['entries'], [])
        self.assertEqual(report['counts']['domains'], dict.fromkeys(DOMAINS, 0))

    def test_json_user_errors_stay_on_stderr(self):
        for args in (['--json'], ['--json', '--index', 'missing.md'],
                     ['--json', '--index', str(self.root.parent / 'outside.md')],
                     ['--json', '--unknown']):
            with self.subTest(args=args):
                result = self.run_index(document(), 2, args)
                self.assertEqual(result.stdout, '')
                self.assertNotEqual(result.stderr, '')
        self.index.write_bytes(b'\xff')
        result = subprocess.run([sys.executable, '-B', str(self.root / 'tools/check_code_index.py'),
                                 '--json', '--index', str(self.index)], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b'')
        self.assertIn(b'read/call error:', result.stderr)

    def test_rejections(self):
        for old, new in (
            ('## 测试', '## Other'), ('TEST01 Module', 'CORE01 Module'),
            ('- 职责：Fixture scope\n', ''), ('缺失：fixture has no test', '缺失：'),
            ('(source.py)', '(missing.py)'), ('(source.py)', '(Source.py)'),
            ('(#top)', '(#absent)'), ('id="top"', 'id="bad anchor"'),
            ('状态：已实现', '状态：完成'), ('- 前提：', '- unknown：'),
            ('57de3ecedf66a86b331868b6159a65a25f015322', 'short'),
            ('(source.py)', '(../outside.py)'), ('(source.py)', '(C:/outside.py)'),
            ('(source.py)', '(source.py?query=1)'), ('(source.py)', '(source%ZZ.py)'),
            ('[source](source.py)', '[source][ref]'),
        ):
            with self.subTest(old=old, new=new):
                self.run_index(document().replace(old, new))

    def test_empty(self):
        self.run_index('# Empty\n' + '\n'.join('## ' + d for d in DOMAINS))

    def test_field_whitespace(self):
        self.run_index(document().replace('：', '： '), 0)

    def test_duplicate_anchor(self):
        self.run_index(document() + '\n<a id="top"></a>\n')

    def test_local_file_anchor(self):
        (self.root / 'target.md').write_text('<a id="entry"></a>\n', encoding='utf-8')
        self.run_index(document().replace('(source.py)', '(target.md#entry)'), 0)
        self.run_index(document().replace('(source.py)', '(target.md#missing)'))

    def test_unicode_spaces_and_percent(self):
        (self.root / '中文 file%.py').write_text('pass', encoding='utf-8')
        self.run_index(document().replace('(source.py)', '(<中文%20file%25.py>)'), 0)

    def test_relative_cwd_and_index_relative_links(self):
        (self.root / 'other').mkdir()
        self.run_index(document(), 0, ['--index', '../index.md'], self.root / 'other')

    def test_external_only_cannot_supply_source(self):
        self.run_index(document().replace('(source.py)', '(https://example.test/x)'))

    def test_external_reported_without_access(self):
        result = self.run_index(document() + '\n[external](https://invalid.invalid)\n', 0)
        self.assertIn('external', result.stdout)

    def test_directory_not_source(self):
        self.run_index(document().replace('(source.py)', '(tools/)'))

    def test_unknown_markdown(self):
        for extra in ('\n#### Unknown\n', '\n| table |\n', '\n[ref]: source.py\n', '\n![image](source.py)\n', '\n1. numbered item\n', '\n<img src="missing.png">\n'):
            with self.subTest(extra=extra):
                self.run_index(document() + extra)

    def test_read_and_encoding_errors(self):
        self.run_index(document(), 2, ['--index', 'missing.md'])
        self.index.write_bytes(b'\xff')
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(self.root / 'tools/check_code_index.py'),
                                 '--index', str(self.index)], capture_output=True)
        self.assertEqual(result.returncode, 2)

    def test_document_command_is_never_executed(self):
        command = 'python -c "from pathlib import Path; Path(\'sentinel\').touch()"'
        self.run_index(document().replace('未提供：read only', command), 0)
        _, report = self.run_json(document().replace('未提供：read only', command))
        self.assertEqual(report['entries'][0]['fields']['执行'], command)
        self.assertFalse((self.root / 'sentinel').exists())

    def test_bad_arguments(self):
        self.run_index(document(), 2, ['--unknown'])

    def test_outside_index(self):
        self.run_index(document(), 2, ['--index', str(self.root.parent / 'outside.md')])

    def test_external_symlink(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / 'outside.py'
            target.write_text('pass', encoding='utf-8')
            try:
                (self.root / 'linked.py').symlink_to(target)
            except OSError as error:
                self.skipTest(f'OS symlink privilege unavailable: {error}')
            self.run_index(document().replace('(source.py)', '(linked.py)'))
            _, report = self.run_json(document().replace('(source.py)', '(linked.py)'), 1)
            self.assertEqual(report['entries'][0]['paths']['files'], [])


if __name__ == '__main__':
    unittest.main()
