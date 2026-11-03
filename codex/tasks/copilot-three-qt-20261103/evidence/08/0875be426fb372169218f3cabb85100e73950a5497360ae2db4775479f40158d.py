#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: python .omo/evidence/copilot-publish-20261104/verifier/validate.py
"""Capture real verifier CLI scenarios in private, retained temporary fixtures."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import _winapi


def main() -> int:
    evidence = Path(__file__).resolve().parent
    checkout = evidence.parents[3]
    script = checkout / "codex/tasks/copilot-three-qt-20261103/verify_handoff.py"
    source = script.read_bytes()
    tree = ast.parse(source, feature_version=(3, 12))
    imports = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    calls = {node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
             for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, (ast.Attribute, ast.Name))}
    source_checks = {"syntaxPython312": True,
                     "stdlibOnly": imports <= sys.stdlib_module_names,
                     "noExecutionOrWrites": not calls.intersection({
                         "eval", "exec", "compile", "system", "popen", "run", "Popen",
                         "write_text", "write_bytes", "unlink", "remove", "rmdir", "mkdir"})}
    assert all(source_checks.values()), source_checks
    fixture_root = Path(tempfile.mkdtemp(prefix="fixtures-", dir=evidence))
    base = {"schema": "copilot-handoff-bundle-1", "files": [{
        "path": "data.bin", "bytes": 3,
        "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "sourceLocator": r"C:\Old\Evidence\original.bin",
        "originAliases": ["old/evidence/original.bin"]}]}
    records = []
    blockers = []

    def run(name: str, changes: dict | None = None) -> None:
        # Given: each scenario owns a fresh directory and a small manifest.
        options = changes or {}
        root = fixture_root / name
        root.mkdir()
        (root / "data.bin").write_bytes(options.get("payload", b"abc"))
        manifest = copy.deepcopy(base)
        entry = manifest["files"][0]
        entry.update(options.get("entry", {}))
        manifest.update(options.get("manifest", {}))
        if options.get("duplicate"):
            duplicate = copy.deepcopy(entry)
            duplicate["path"] = options["duplicate"]
            manifest["files"].append(duplicate)
        if options.get("ambiguous"):
            (root / "other.bin").write_bytes(b"abc")
            other = copy.deepcopy(entry)
            other["path"] = "other.bin"
            manifest["files"].append(other)
        if options.get("missing"):
            (root / "data.bin").unlink()
        if options.get("link"):
            link = root / "link"
            try:
                os.symlink(root / "data.bin", link)
            except OSError as exc:
                artifact = evidence / f"{name}.json"
                blocker = {"scenario": name, "status": "BLOCKED", "winerror": exc.winerror,
                           "reason": "Host rejected creation of private symlink fixture",
                           "artifact": str(artifact)}
                artifact.write_text(json.dumps(blocker, indent=2), encoding="utf-8")
                blockers.append(blocker)
                return
            entry["path"] = "link"
        if options.get("parent_link"):
            (root / "real").mkdir()
            (root / "real/data.bin").write_bytes(b"abc")
            _winapi.CreateJunction(str(root / "real"), str(root / "linked"))
            entry["path"] = "linked/data.bin"
        if options.get("root_link"):
            linked_root = fixture_root / f"{name}-junction"
            _winapi.CreateJunction(str(root), str(linked_root))
        manifest_path = root / "bundle-manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        if options.get("invalid_json"):
            manifest_path.write_text("{private malformed input", encoding="utf-8")
        if options.get("missing_manifest"):
            manifest_path.unlink()
        invoked_script = script
        argv = [sys.executable, "-I", "-B", str(invoked_script),
                "--root", str(linked_root if options.get("root_link") else root),
                "--manifest", str(manifest_path)]
        if options.get("defaults"):
            invoked_script = root / "codex/tasks/copilot-three-qt-20261103/verify_handoff.py"
            invoked_script.parent.mkdir(parents=True)
            invoked_script.write_bytes(source)
            (invoked_script.parent / "bundle-manifest.json").write_bytes(manifest_path.read_bytes())
            argv = [sys.executable, "-I", "-B", str(invoked_script)]
        if "resolve" in options:
            argv.extend(["--resolve", options["resolve"]])
        if options.get("bad_argument"):
            argv.append("--private-invalid-option")
        before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in root.rglob("*") if p.is_file() and not p.is_symlink()}
        # When: launch the actual CLI with no shell, network, or recorded command.
        process = subprocess.run(argv, capture_output=True, text=True, timeout=10,
                                 cwd=evidence, check=False)
        artifact = evidence / f"{name}.json"
        record = {"scenario": name, "invocation": argv, "cwd": str(evidence),
                  "exitCode": process.returncode, "stdout": process.stdout,
                  "stderr": process.stderr, "artifact": str(artifact)}
        artifact.write_text(json.dumps(record, indent=2), encoding="utf-8")
        # Then: check exit status, bounded JSON, errors, resolve result and no writes.
        result = json.loads(process.stdout)
        codes = {item["code"] for item in result["errors"]}
        expected = set(options.get("errors", []))
        checks = [process.returncode == int(bool(expected)), not process.stderr,
                  expected == codes, len(process.stdout) < 4096,
                  "abc" not in process.stdout, "private" not in process.stdout]
        if options.get("verified") is not None:
            resolved = result.get("resolved", {})
            checks.extend([resolved.get("path") == "data.bin",
                           resolved.get("verified") is options["verified"],
                           resolved.get("sha256") == hashlib.sha256(
                               options.get("normalized", options.get("payload", b"abc"))).hexdigest()])
        if "passed" in options:
            checks.append(result["counts"]["passed"] == options["passed"])
        after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.rglob("*") if p.is_file() and not p.is_symlink()}
        checks.extend([before == after, not (root / "COMMAND_EXECUTED").exists()])
        record.update({"binaryObservable": {"expectedExitCode": int(bool(expected)),
                       "expectedErrorCodes": sorted(expected), "readOnly": before == after,
                       "allAssertionsPassed": all(checks)}, "result": result})
        artifact.write_text(json.dumps(record, indent=2), encoding="utf-8")
        records.append({"scenario": name, "passed": all(checks), "artifact": str(artifact)})

    run("normal", {"passed": 1})
    run("hash_corrupt", {"payload": b"abd", "errors": ["sha256_mismatch"]})
    run("size_corrupt", {"payload": b"abcd", "errors": ["size_mismatch", "sha256_mismatch"]})
    run("missing", {"missing": True, "errors": ["missing"]})
    for name, path in [("escape", "../outside"), ("escape_backslash", r"..\outside"),
                       ("absolute_posix", "/etc/passwd"), ("absolute_windows", r"C:\outside"),
                       ("drive_relative", "C:outside"), ("unc", r"\\server\share\file"),
                       ("ads", "data.bin:stream"), ("trailing_dot", "data.bin.")]:
        run(name, {"entry": {"path": path}, "errors": ["path_unsafe"]})
    normalized = b"a\nb\rc\n"
    lf_entry = {"hashMode": "lf", "bytes": len(normalized),
                "sha256": hashlib.sha256(normalized).hexdigest()}
    run("lf", {"payload": b"a\r\nb\rc\n", "entry": lf_entry, "passed": 1,
               "resolve": "OLD//evidence\\ORIGINAL.bin", "verified": True,
               "normalized": normalized})
    run("raw_crlf", {"payload": b"a\r\nb\rc\n", "entry": {**lf_entry, "hashMode": "raw"},
                     "errors": ["size_mismatch", "sha256_mismatch"]})
    run("resolve_source", {"resolve": "c://OLD\\\\Evidence//ORIGINAL.BIN", "verified": True})
    run("resolve_alias", {"resolve": "OLD//evidence\\ORIGINAL.bin", "verified": True})
    run("resolve_missing", {"resolve": "absent/history.bin", "errors": ["resolve_missing"]})
    run("resolve_corrupt", {"payload": b"abd", "resolve": "old/evidence/original.bin",
                            "verified": False, "errors": ["sha256_mismatch"]})
    run("resolve_ambiguous", {"ambiguous": True, "resolve": "old/evidence/original.bin",
                              "errors": ["resolve_ambiguous"]})
    run("duplicate", {"duplicate": "./DATA.bin", "errors": ["duplicate_path"]})
    run("symlink", {"link": True, "errors": ["link_forbidden"]})
    run("parent_junction", {"parent_link": True, "errors": ["link_forbidden"]})
    run("root_junction", {"root_link": True, "errors": ["link_forbidden"]})
    run("schema", {"manifest": {"schema": "wrong"}, "errors": ["schema_invalid"]})
    run("files_type", {"manifest": {"files": {}}, "errors": ["files_invalid"]})
    run("entry_type", {"manifest": {"files": [42]}, "errors": ["entry_type"]})
    run("bytes_boolean", {"entry": {"bytes": True}, "errors": ["bytes_invalid"]})
    run("sha_invalid", {"entry": {"sha256": "private"}, "errors": ["sha256_invalid"]})
    run("hash_mode", {"entry": {"hashMode": "other"}, "errors": ["hash_mode_invalid"]})
    run("aliases_type", {"entry": {"originAliases": [42]}, "errors": ["locators_invalid"]})
    run("invalid_json", {"invalid_json": True, "errors": ["input_unreadable"]})
    run("missing_manifest", {"missing_manifest": True, "errors": ["missing"]})
    run("bad_argument", {"bad_argument": True, "errors": ["arguments"]})
    run("defaults", {"defaults": True, "passed": 1})
    run("unknown_fields", {"manifest": {"command": "echo private > COMMAND_EXECUTED"},
                           "entry": {"command": "echo private > COMMAND_EXECUTED"}, "passed": 1})
    review = {"source": str(script), "sha256": hashlib.sha256(source).hexdigest(),
              "python": sys.version, "executable": sys.executable,
              "syntax": "PASS", "pureLOC": sum(bool(line.strip()) and not line.lstrip().startswith("#")
                                                for line in source.decode().splitlines()),
              "imports": sorted(imports), "binaryChecks": source_checks,
              "scope": "handoff manifest verification only; standard library; no subprocess in verifier",
              "architecturalReview": "Single responsibility; typed parsed entries; exhaustive hash modes; no Any/cast/ignore; input guards only; CLI assertions cover behavior; no helpers for trivial one-off operations; no parameter bloat; no setters/deletion in verifier; positive naming; no logging framework.",
              "limitations": "Independent review not performed; user prohibited agents/network/git/build. Real bundle manifest absent at initial inspection."}
    (evidence / "source-review.json").write_text(json.dumps(review, indent=2), encoding="utf-8")
    summary = {"passed": sum(item["passed"] for item in records), "total": len(records),
               "blocked": blockers,
               "fixtureRoot": str(fixture_root), "sourceReview": str(evidence / "source-review.json"),
               "scenarios": records}
    (evidence / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"passed": summary["passed"], "total": summary["total"],
                      "blocked": len(blockers),
                      "artifact": str(evidence / "summary.json")}))
    return int(summary["passed"] != summary["total"])


if __name__ == "__main__":
    raise SystemExit(main())
