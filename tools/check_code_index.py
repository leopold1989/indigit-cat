"""Read-only validator for docs/CODE_INDEX.md's deliberately small format.

No source-language parser, command execution, network access or generated index.
"""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

DOMAINS = dict(zip(('仿真核心', '应用层', '适配器', '界面', '数据处理', '测试'),
                   ('CORE', 'APP', 'ADAPTER', 'UI', 'DATA', 'TEST')))
FIELDS = ('领域', '状态', '职责', '文件', '入口', '测试', '执行', '前提', '依据', '核对版本')
LINK = re.compile(r'\[([^\[\]\n]+)\]\((<[^<>\n]+>|[^()\s]+)\)')
ANCHOR = re.compile(r'<a id="([A-Za-z][A-Za-z0-9_-]*)"></a>')


@dataclass
class Entry:
    identity: str
    domain: str | None
    title: str
    line: int
    fields: dict = field(default_factory=dict)
    field_lines: dict = field(default_factory=dict)


def exact_path(root: Path, candidate: Path) -> Path:
    """Check lexical spelling even on Windows, then reject resolved escapes."""
    relative = candidate.relative_to(root)
    current = root
    for part in relative.parts:
        if part == '..':
            current = current.parent
        else:
            if part not in {child.name for child in current.iterdir()}:
                raise ValueError(f'missing path or case mismatch: {candidate}')
            current = current / part
        if not current.resolve().is_relative_to(root):
            raise ValueError(f'outside repository: {candidate}')
    return current


def anchors(text: str) -> set[str]:
    found = ANCHOR.findall(text)
    if len(found) != len(set(found)):
        raise ValueError('duplicate explicit anchor')
    return set(found)


def parse_index(root: Path, index: Path) -> dict:
    """Parse and validate once for both human and machine-readable output."""
    source = index.read_text(encoding='utf-8-sig')
    errors = []
    entries = []
    areas = []
    external = set()
    entry = None
    area = None
    local_files = {}
    field_lines = {}
    try:
        anchors(source)
    except ValueError as error:
        errors.append(f'INDEX {index}: {error}')

    def problem(line, reason):
        errors.append(f'{entry.identity if entry else "INDEX"} {index}:{line}: {reason}')

    for number, line in enumerate(source.splitlines(), 1):
        if not line.strip():
            continue
        if line.startswith('## '):
            area = line[3:]
            areas.append(area)
            entry = None
            if area not in DOMAINS:
                problem(number, f'unknown domain: {area}')
        elif line.startswith('### '):
            match = re.fullmatch(r'### ((?:CORE|APP|ADAPTER|UI|DATA|TEST)[0-9]+) (.+)', line)
            if not match:
                problem(number, 'invalid H3 stable ID/title')
                entry = None
            else:
                entry = Entry(match[1], area, match[2], number)
                entries.append(entry)
        elif line.startswith('- '):
            match = re.fullmatch(r'- ([^：]+)：(.+)', line)
            if not entry or not match or match[1] not in FIELDS:
                problem(number, 'unknown field or field outside entry')
            elif match[1] in entry.fields:
                problem(number, f'duplicate field: {match[1]}')
            else:
                entry.fields[match[1]] = match[2].strip()
                entry.field_lines[match[1]] = number
                field_lines[(entry.identity, match[1])] = number
        elif line.startswith('# ') and not areas:
            pass
        elif ANCHOR.fullmatch(line):
            pass
        elif line.startswith(('#', '|', '>', '```', '~~~', '* ', '+ ')) or re.match(r'^\s*\d+[.)]\s', line):
            problem(number, 'unsupported index structure')

        # Inline links and exact ASCII anchors are the only supported markup references.
        remainder = LINK.sub('', line)
        remainder = ANCHOR.sub('', remainder)
        if '[' in remainder or ']' in remainder or re.search(r'<[A-Za-z/!]', remainder) or '![' in line:
            problem(number, 'unsupported/malformed link or anchor')
        for match in LINK.finditer(line):
            target = match[2].removeprefix('<').removesuffix('>')
            try:
                url = urlsplit(target)
                if url.scheme in ('https', 'http', 'mailto'):
                    external.add(target)
                    continue
                if url.scheme or url.netloc or url.query or '\\' in target:
                    raise ValueError('unsupported/absolute link')
                if re.search(r'%(?![0-9a-fA-F]{2})', target):
                    raise ValueError('invalid percent encoding')
                name = unquote(url.path, errors='strict')
                fragment = unquote(url.fragment, errors='strict')
                if Path(name).is_absolute() or re.match(r'^[A-Za-z]:', name):
                    raise ValueError('absolute link')
                candidate = index.parent / name if name else index
                resolved = exact_path(root, candidate)
                if fragment:
                    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', fragment):
                        raise ValueError('anchor must be explicit ASCII')
                    if fragment not in anchors(resolved.read_text(encoding='utf-8-sig')):
                        raise ValueError(f'missing explicit anchor: {fragment}')
                if resolved.is_file() and entry:
                    local_files.setdefault((entry.identity, number), []).append({
                        'path': resolved.resolve().relative_to(root).as_posix(),
                        'fragment': fragment,
                    })
            except (OSError, ValueError, UnicodeError) as error:
                problem(number, f'{target}: {error}')

    if len(areas) != 6 or set(areas) != set(DOMAINS):
        errors.append(f'INDEX {index}: expected each of six domains exactly once')
    ids = set()
    coverage = {domain: 0 for domain in DOMAINS}
    for entry in entries:
        identity, domain, fields, number = entry.identity, entry.domain, entry.fields, entry.line
        def fail(reason):
            errors.append(f'{identity} {index}:{number}: {reason}')
        if identity in ids:
            fail('duplicate ID')
        ids.add(identity)
        if domain in DOMAINS:
            coverage[domain] += 1
            if not identity.startswith(DOMAINS[domain]):
                fail('ID prefix does not match domain')
        for field in FIELDS:
            if not fields.get(field):
                fail(f'missing field: {field}')
        if fields.get('领域') != domain:
            fail('领域 field does not match section')
        if fields.get('状态') not in ('已实现', '独立原型', '计划项', '待确认'):
            fail('invalid 状态')
        for field, value in fields.items():
            if value in ('缺失', '未提供', '缺失：', '未提供：'):
                fail(f'{field}: missing reason')
            if field in ('文件', '入口', '测试'):
                has_file = bool(local_files.get((identity, field_lines[(identity, field)])))
                if not has_file and not re.fullmatch(r'缺失：\s*\S.*', value):
                    fail(f'{field}: requires local file link or 缺失：reason')
                if field in ('文件', '入口') and fields.get('状态') in ('已实现', '独立原型') and not has_file:
                    fail(f'{field}: implemented module requires source file')
        if not re.match(r'^[0-9a-f]{40}(?:$|；)', fields.get('核对版本', '')):
            fail('核对版本 requires full source SHA')
    if not entries or not all(coverage.values()):
        errors.append(f'INDEX {index}: empty index/domain cannot pass')
    return {
        'schemaVersion': 1,
        'entries': [{
            'id': entry.identity,
            'title': entry.title,
            'domain': entry.domain,
            'fields': {name: entry.fields.get(name) for name in FIELDS},
            'paths': {key: local_files.get((entry.identity, entry.field_lines.get(name)), [])
                      for key, name in (('files', '文件'), ('entryPoints', '入口'), ('tests', '测试'))},
        } for entry in entries],
        'counts': {'entries': len(entries), 'domains': coverage,
                   'errors': len(errors), 'externalTargets': len(external)},
        'errors': errors,
        'externalTargets': sorted(external),
    }


def check(root: Path, index: Path, json_output: bool = False) -> int:
    report = parse_index(root, index)
    if json_output:
        # ASCII escaping also makes Unicode documents portable to non-UTF-8 consoles.
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return 1 if report['errors'] else 0
    for error in report['errors']:
        print(error)
    for target in report['externalTargets']:
        print(f'external (not visited): {target}')
    counts = report['counts']
    print(f'entries={counts["entries"]}; coverage=' + ', '.join(f'{d}:{n}' for d, n in counts['domains'].items()))
    print(f'errors={counts["errors"]}; external={counts["externalTargets"]}')
    return 1 if report['errors'] else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', required=True, type=Path)
    parser.add_argument('--json', action='store_true', help='emit schemaVersion 1 JSON on stdout')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    index = args.index.absolute()
    try:
        index = exact_path(root, index)
        return check(root, index, args.json)
    except (OSError, ValueError, UnicodeError) as error:
        print(f'INDEX {index}: read/call error: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
