#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: python verify_handoff.py [--root CHECKOUT] [--manifest JSON]
#             [--resolve HISTORICAL_PATH]
"""Read-only verification of explicitly listed handoff bundle files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import NotRequired, TypedDict, assert_never

type Json = None | bool | int | float | str | list[Json] | dict[str, Json]


@dataclass(frozen=True, slots=True)
class Failure(Exception):
    code: str

    def __str__(self) -> str:
        return self.code


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise Failure("arguments")


class HashMode(StrEnum):
    RAW = "raw"
    LF = "lf"


@dataclass(frozen=True, slots=True)
class Entry:
    path: str
    size: int
    digest: str
    mode: HashMode
    locators: tuple[str, ...]


class Error(TypedDict):
    code: str
    index: int | None


class HashResult(TypedDict):
    path: str
    bytes: int
    sha256: str
    hashMode: HashMode
    verified: bool


class Counts(TypedDict):
    files: int
    checked: int
    passed: int
    errors: int


class Report(TypedDict):
    counts: Counts
    errors: list[Error]
    resolved: NotRequired[HashResult]


def locator_key(value: str) -> str:
    return re.sub(r"[\\/]+", "/", value).casefold()


def parse_entry(raw: Json) -> Entry:
    """Parse only supported manifest fields; never interpret command fields."""
    if not isinstance(raw, dict):
        raise Failure("entry_type")
    path, size, digest = raw.get("path"), raw.get("bytes"), raw.get("sha256")
    mode = raw.get("hashMode", "raw")
    source, aliases = raw.get("sourceLocator", ""), raw.get("originAliases", [])
    if not isinstance(path, str) or not path or "\x00" in path:
        raise Failure("path_invalid")
    parts = path.replace("\\", "/").split("/")
    windows = PureWindowsPath(path)
    if (windows.drive or windows.root or PurePosixPath(path).is_absolute()
            or ".." in parts or ":" in path
            or any(p.endswith((" ", ".")) for p in parts if p != ".")
            or windows.is_reserved()):
        raise Failure("path_unsafe")
    path = PurePosixPath(path.replace("\\", "/")).as_posix()
    if path == ".":
        raise Failure("path_invalid")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise Failure("bytes_invalid")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
        raise Failure("sha256_invalid")
    if not isinstance(mode, str):
        raise Failure("hash_mode_invalid")
    try:
        hash_mode = HashMode(mode)
    except ValueError:
        raise Failure("hash_mode_invalid") from None
    if not isinstance(source, str) or not isinstance(aliases, list):
        raise Failure("locators_invalid")
    locators = [source]
    for alias in aliases:
        if not isinstance(alias, str):
            raise Failure("locators_invalid")
        locators.append(alias)
    return Entry(path, size, digest.lower(), hash_mode, tuple(locators))


def reject_links(path: Path) -> None:
    """Reject links and Windows junctions before resolving or reading a path."""
    for component in (*reversed(path.parents), path):
        if component.is_symlink() or component.is_junction():
            raise Failure("link_forbidden")


def check_file(root: Path, entry: Entry) -> HashResult:
    target = root / entry.path
    reject_links(target)
    target = target.resolve(strict=True)
    if not target.is_relative_to(root):
        raise Failure("path_escape")
    if not stat.S_ISREG(target.stat().st_mode):
        raise Failure("not_regular_file")
    data = target.read_bytes()
    match entry.mode:
        case HashMode.LF:
            data = data.replace(b"\r\n", b"\n")
        case HashMode.RAW:
            pass
        case unreachable:
            assert_never(unreachable)
    digest = hashlib.sha256(data).hexdigest()
    return {"path": entry.path, "bytes": len(data), "sha256": digest,
            "hashMode": entry.mode,
            "verified": len(data) == entry.size and digest == entry.digest}


def main() -> int:
    errors: list[Error] = []
    results: list[HashResult] = []
    matches = checked = passed = total = 0
    index: int | None = None
    try:
        parser = Parser(add_help=False, allow_abbrev=False)
        parser.add_argument("--root", type=Path, default=Path(__file__).absolute().parents[3])
        parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("bundle-manifest.json"))
        parser.add_argument("--resolve")
        args = parser.parse_args()
        resolve: str | None = args.resolve
        root = args.root.absolute()
        reject_links(root)
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise Failure("root_not_directory")
        manifest = args.manifest.absolute()
        reject_links(manifest)
        raw: Json = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("schema") != "copilot-handoff-bundle-1":
            raise Failure("schema_invalid")
        files = raw.get("files")
        if not isinstance(files, list):
            raise Failure("files_invalid")
        total = len(files)
        seen: set[str] = set()
        for index, item in enumerate(files):
            try:
                entry = parse_entry(item)
                key = entry.path.casefold()
                if key in seen:
                    raise Failure("duplicate_path")
                seen.add(key)
                selected = resolve is not None and any(
                    value and locator_key(value) == locator_key(resolve)
                    for value in entry.locators)
                matches += int(selected)
                result = check_file(root, entry)
                checked += 1
                passed += int(result["verified"])
                if selected:
                    results.append(result)
                if result["bytes"] != entry.size:
                    errors.append({"code": "size_mismatch", "index": index})
                if result["sha256"] != entry.digest:
                    errors.append({"code": "sha256_mismatch", "index": index})
            except Failure as exc:
                errors.append({"code": exc.code, "index": index})
            except FileNotFoundError:
                errors.append({"code": "missing", "index": index})
            except (OSError, ValueError, RuntimeError):
                errors.append({"code": "file_unreadable", "index": index})
        index = None
        if resolve is not None and matches != 1:
            raise Failure("resolve_missing" if matches == 0 else "resolve_ambiguous")
    except Failure as exc:
        errors.append({"code": exc.code, "index": index})
    except FileNotFoundError:
        errors.append({"code": "missing", "index": index})
    except (OSError, ValueError, RuntimeError):
        errors.append({"code": "input_unreadable", "index": index})
    report: Report = {"counts": {"files": total, "checked": checked, "passed": passed,
                                 "errors": len(errors)}, "errors": errors[:20]}
    if matches == 1 and results:
        report["resolved"] = results[0]
    print(json.dumps(report, ensure_ascii=True, separators=(",", ":")))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
