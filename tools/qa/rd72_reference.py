"""Read a bounded, single-snapshot RD72 analytical CSV."""

import csv
import hashlib
import io
import math
import re
import stat
from dataclasses import dataclass
from pathlib import Path


MAX_TABLE_BYTES = 256 * 1024
MAX_LINE_CHARS = 4096
MAX_DATA_ROWS = 512
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


@dataclass
class ReferenceTable:
    sha256: str | None
    rows: dict[tuple[str, str], dict]
    issues: list[dict]


def _key(cells: list[str]) -> tuple[str, str] | None:
    if len(cells) >= 2 and _ID.fullmatch(cells[0]) and _ID.fullmatch(cells[1]):
        return cells[0], cells[1]
    return None


def _parse(line: str) -> list[str]:
    return next(csv.reader([line], strict=True))


def _key_prefix(line: str) -> tuple[str, str] | None:
    # IDs have no embedded comma. Keep a key identifiable even when a later column cannot be parsed.
    try:
        return _key(_parse(",".join(line.split(",", 2)[:2])))
    except csv.Error:
        return None


def load_table(path: Path, fields: tuple[str, ...]) -> ReferenceTable:
    table = ReferenceTable(None, {}, [])

    def report(code, reason, line=None, **details):
        table.issues.append({"file": path.name, "line": line, "code": code, "reason": reason} | details)

    try:
        if not stat.S_ISREG(path.stat().st_mode):
            report("input_io", "reference path is not a regular file")
            return table
        with path.open("rb") as stream:
            data = stream.read(MAX_TABLE_BYTES + 1)
    except FileNotFoundError:
        report("missing_file", "reference file is missing")
        return table
    except OSError as error:
        report("input_io", "cannot read reference file", errno=error.errno)
        return table

    if len(data) > MAX_TABLE_BYTES:
        report("byte_limit", f"reference exceeds {MAX_TABLE_BYTES} bytes")
        return table
    table.sha256 = hashlib.sha256(data).hexdigest()
    try:
        lines = list(io.StringIO(data.decode("utf-8"), newline=""))
    except UnicodeDecodeError as error:
        report("encoding", "invalid UTF-8", byte_offset=error.start)
        return table
    if len(lines) > MAX_DATA_ROWS + 1:
        report("row_limit", f"reference exceeds {MAX_DATA_ROWS} data rows")
        return table

    # These schemas contain only IDs and scalars, each on one physical line.
    # A malformed quote must not consume subsequent independent records.
    if not lines:
        report("header", "CSV header is missing", 1)
        return table
    if len(lines[0]) > MAX_LINE_CHARS:
        report("line_limit", f"CSV line exceeds {MAX_LINE_CHARS} characters", 1)
        return table
    try:
        header = _parse(lines[0])
    except csv.Error:
        report("csv_syntax", "invalid CSV header syntax", 1)
        return table
    if tuple(header) != ("candidate_id", "scenario_id", *fields):
        report("header", "CSV header or units differ from the expected schema", 1)
        return table

    seen: dict[tuple[str, str], int] = {}
    for line_no, line in enumerate(lines[1:], 2):
        cells = None
        if len(line) > MAX_LINE_CHARS:
            report("line_limit", f"CSV line exceeds {MAX_LINE_CHARS} characters", line_no)
        else:
            try:
                cells = _parse(line)
            except csv.Error:
                report("csv_syntax", "invalid CSV row syntax", line_no)
        key = _key(cells) if cells is not None else _key_prefix(line)
        if key is not None:
            if key in seen:
                report("duplicate", "duplicate reference key", line_no,
                       candidate_id=key[0], scenario_id=key[1], first_line=seen[key])
                table.rows.pop(key, None)
                continue
            seen[key] = line_no
        if cells is None:
            continue
        if len(cells) != len(header):
            report("column_count", "CSV row has missing or extra columns", line_no)
            continue
        if key is None:
            report("identifier", "candidate_id and scenario_id must be valid nonempty IDs", line_no)
            continue
        values = {}
        for field, cell in zip(fields, cells[2:], strict=True):
            if not cell.strip():
                report("empty_value", "empty numeric value", line_no, field=field)
                continue
            try:
                value = float(cell)
            except ValueError:
                report("non_numeric", "invalid numeric value", line_no, field=field)
                continue
            if not math.isfinite(value):
                report("non_finite", "non-finite numeric value", line_no, field=field)
                continue
            values[field] = value
        if len(values) == len(fields):
            table.rows[key] = {"line": line_no, **values}
    return table
