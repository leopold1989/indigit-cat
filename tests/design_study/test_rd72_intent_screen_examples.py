"""Static checks for the intent-screen paste examples.

Fence text is compared with locked snippets and with the reviewed
DESIGN_INTENT examples. This module does not exec, compile, or shell out
to Markdown. The real design-intent CLI is called with the known request
bytes. PowerShell 5.1 is not started here.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "tools" / "qa" / "rd72" / "INTENT_SCREEN.md"
DESIGN = ROOT / "tools" / "qa" / "rd72" / "DESIGN_INTENT.md"
_SCREEN_SCHEMA = "rd72-design-intent-screen-1"
_FROZEN = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
_SOURCE_SHA = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
_SOURCE = "\n".join((
    "import subprocess, sys",
    "data = b'{\"schema\":\"rd72-design-intent-1\",\"parameter\":\"mass-kg\",\"target\":\"1540\",\"unit\":\"kg\"}'",
    "raise SystemExit(subprocess.run([sys.executable, \"-B\", \"-m\", \"tools.qa.rd72_design_intent\", \"--input\", \"tools/qa/rd72/pilot.json\", \"--include-screen\"], input=data).returncode)",
))
_DRAG_LINE = "data = b'{\"schema\":\"rd72-design-intent-1\",\"parameter\":\"drag-area-m2\",\"target\":\"0.61\",\"unit\":\"m^2\"}'"
_POSIX = "python -B - <<'PY'\n" + _SOURCE + "\nPY"
_POWERSHELL = "@'\n" + _SOURCE + "\n'@ | & 'C:\\Python312\\python.exe' -B -"
_ROW = re.compile(
    r"^\| (质量|风阻) \| (\d+) \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|$",
    re.M,
)
_DATA_LINE = re.compile(r"^data = b'([^']*)'$")
_DESIGN_FENCES = (
    ("text", "f69dc5645129e42115117ea34060edf0a6ff180931e9469ff848ceafa92b7849"),
    ("text", "d799a4bac1e603730f2dc483a34ffdbdaf91c8aa9bae163f6e21ba3dcadd2cd2"),
    ("text", "cae8d5b740a272c544d438c9369fba70bd0fb8f25a1699f1a059c165cbaca36f"),
    ("text", "5b914c20c4c7d82cc6ce0a7dc7cfd872cd06ed8a5997d5504a29056aee8eb52e"),
    ("json", "04850938f9913cf5ef58bd1d569b08dfb63fd2d11ee9f4f1712542271bf79272"),
    ("powershell", "6ae46c60673457c2bb51de838250399e873c31dd912fb2cef87a10519208310a"),
    ("sh", "e7974162df00bd81fa90984eab0dfaaace1eeb296ed2c413fa4f3c9173791a7e"),
)
_LABELS = {"质量": "mass-kg", "风阻": "drag-area-m2"}
_BANNED_FENCE = (
    "shell=True",
    "eval(",
    "exec(",
    "Invoke-Expression",
    "EncodedCommand",
    "ExecutionPolicy",
    "Bypass",
    "Out-File",
    "python -c",
    "-Command",
    "os.environ",
    "encoding=",
    "text=True",
    "json.dumps",
    "open(",
    "__import__",
)


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _fences(text: str) -> list[tuple[str, str]]:
    normalized = _normalize(text)
    found = []
    cursor = 0
    while True:
        start = normalized.find("```", cursor)
        if start < 0:
            return found
        newline = normalized.find("\n", start)
        if newline < 0:
            raise AssertionError("unclosed fence")
        language = normalized[start + 3:newline].strip()
        finish = normalized.find("\n```", newline + 1)
        if finish < 0:
            raise AssertionError(f"unclosed {language} fence")
        found.append((language, normalized[newline + 1:finish]))
        cursor = finish + 4


def _strip(text: str) -> str:
    normalized = _normalize(text)
    pieces = []
    cursor = 0
    for language, _body in _fences(normalized):
        needle = f"```{language}\n"
        start = normalized.find(needle, cursor)
        finish = normalized.find("\n```", start + len(needle))
        pieces.append(normalized[cursor:start])
        cursor = finish + 4
    pieces.append(normalized[cursor:])
    return "".join(pieces)


def _bytes_of(line: str) -> bytes:
    match = _DATA_LINE.fullmatch(line)
    if match is None:
        raise AssertionError("data line is not a fixed bytes literal")
    return match.group(1).encode("ascii")


def _accept(code: int, stdout: bytes, stderr: bytes, raw: bytes, edited: str) -> bool:
    if code != 0 or stderr != b"" or not stdout:
        return False
    if not stdout.isascii() or stdout.count(b"\n") != 1 or not stdout.endswith(b"\n"):
        return False
    if len(stdout) > 16384:
        return False
    try:
        payload = json.loads(stdout.decode("ascii"))
    except (UnicodeError, json.JSONDecodeError):
        return False
    rendered = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    if stdout.decode("ascii") != rendered or set(payload) != {"schema", "review", "screen"}:
        return False
    review = payload["review"]
    screen = payload["screen"]
    if payload["schema"] != _SCREEN_SCHEMA:
        return False
    if review["original"]["study_identity"] != _FROZEN or screen["original_study_identity"] != _FROZEN:
        return False
    if review["study_identity"] != screen["proposal_study_identity"] or review["study_identity"] != edited:
        return False
    if review["study_identity"] == _FROZEN:
        return False
    if review["intent_sha256"] != hashlib.sha256(raw).hexdigest():
        return False
    if review["original"]["source_sha256"] != _SOURCE_SHA or screen["source_sha256"] != _SOURCE_SHA:
        return False
    if review["parameter"] != screen["parameter"]:
        return False
    budget = (
        review["affected_case_count"] == 4
        and review["unchanged_case_count"] == 8
        and review["case_count"] == 12
        and review["estimated_rows"] == 48
        and review["estimated_runs"] == 12
        and review["estimated_replays"] == 12
        and review["estimated_invocations"] == 24
        and review["newly_started"] == 0
    )
    if not budget:
        return False
    for item in (review, screen):
        if item["invocations_started"] != 0 or item["results"] != "unknown":
            return False
        if item["scientific_validation"] != "unvalidated":
            return False
        if item["further_runs_authorized"] is not False or item["pilot_write_approved"] is not False:
            return False
    return screen["source"] == "assumed" and review["parameter"]["source"] == "assumed"


class IntentScreenExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.screen = _normalize(SCREEN.read_text(encoding="utf-8"))
        cls.design = _normalize(DESIGN.read_text(encoding="utf-8"))
        cls.screen_fences = _fences(cls.screen)
        cls.design_fences = _fences(cls.design)
        cls.examples = json.loads(next(body for language, body in cls.design_fences if language == "json"))

    def test_screen_fences_are_the_locked_snippets(self) -> None:
        self.assertEqual([language for language, _body in self.screen_fences], ["text", "text", "sh", "powershell", "text"])
        mass, drag, posix, powershell, replacement = (body for _language, body in self.screen_fences)
        self.assertTrue(mass.isascii() and drag.isascii() and posix.isascii() and powershell.isascii())
        self.assertEqual(posix, _POSIX)
        self.assertEqual(powershell, _POWERSHELL)
        self.assertEqual(replacement, _DRAG_LINE)
        self.assertNotIn("\n", mass)
        self.assertNotIn("\n", drag)
        self.assertEqual(_bytes_of(_SOURCE.split("\n")[1]), mass.encode("ascii"))
        self.assertEqual(_bytes_of(replacement), drag.encode("ascii"))
        shared = posix.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        pasted = powershell.split("@'\n", 1)[1].rsplit("\n'@", 1)[0]
        self.assertEqual(shared, pasted)
        self.assertEqual(shared, _SOURCE)
        for body in (posix, powershell, replacement):
            for token in _BANNED_FENCE:
                self.assertNotIn(token, body, token)
        self.assertEqual(powershell.count("tools/qa/rd72/pilot.json"), 1)
        self.assertNotIn("+", _SOURCE)
        self.assertNotIn("f'", _SOURCE)
        self.assertNotIn('f"', _SOURCE)
        self.assertIn("input=data", _SOURCE)
        self.assertTrue(powershell.endswith("'@ | & 'C:\\Python312\\python.exe' -B -"))
        self.assertNotIn(">", powershell)
        self.assertNotIn("wsl", posix.lower())

    def test_request_table_matches_actual_bytes_and_reviewed_examples(self) -> None:
        published = {item["parameter_name"]: item for item in self.examples["examples"]}
        self.assertEqual(set(published), {"mass-kg", "drag-area-m2"})
        rows = {label: (int(size), digest, edited) for label, size, digest, edited in _ROW.findall(self.screen)}
        self.assertEqual(set(rows), {"质量", "风阻"})
        text = {body for language, body in self.screen_fences if language == "text" and body.startswith("{")}
        for label, (size, digest, edited) in rows.items():
            item = published[_LABELS[label]]
            raw = item["intent_bytes"].encode("ascii")
            self.assertEqual(len(raw), size)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            self.assertEqual(item["intent_sha256"], digest)
            self.assertEqual(item["study_identity"], edited)
            self.assertNotEqual(edited, self.examples["frozen"]["study_identity"])
            self.assertIn(raw.decode("ascii"), text)
            self.assertEqual(item["affected_case_count"], 4)
            self.assertEqual(item["unchanged_case_count"], 8)
            self.assertEqual(item["case_count"], 12)
            self.assertEqual(item["estimated_rows"], 48)
            self.assertEqual(item["estimated_invocations"], 24)
            self.assertEqual(item["scientific_validation"], "unvalidated")
            self.assertIs(item["further_runs_authorized"], False)
            self.assertIs(item["pilot_write_approved"], False)
        self.assertEqual(self.examples["frozen"]["study_identity"], _FROZEN)
        self.assertEqual(self.examples["frozen"]["source_sha256"], _SOURCE_SHA)

    def test_links_stay_in_prose_and_reviewed_fences_stay_put(self) -> None:
        screen_prose = _strip(self.screen)
        design_prose = _strip(self.design)
        self.assertIn("](DESIGN_INTENT.md)", screen_prose)
        self.assertIn("](INTENT_SCREEN.md)", design_prose)
        self.assertNotIn("```", screen_prose)
        self.assertNotIn("```", design_prose)
        self.assertEqual(
            [(language, hashlib.sha256(body.encode("utf-8")).hexdigest()) for language, body in self.design_fences],
            list(_DESIGN_FENCES),
        )
        for phrase in ("嵌套引号", "SyntaxError", "-Command -", "不是成功", "不创建文件", "$LASTEXITCODE", "四个条件都要成立"):
            self.assertIn(phrase, screen_prose, phrase)
        for banned in ("ExecutionPolicy", "Bypass", "Out-File"):
            self.assertNotIn(banned, self.screen)

    def test_cli_meets_the_four_conditions_for_both_requests(self) -> None:
        published = {item["parameter_name"]: item for item in self.examples["examples"]}
        for name in ("mass-kg", "drag-area-m2"):
            raw = published[name]["intent_bytes"].encode("ascii")
            result = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", "tools/qa/rd72/pilot.json", "--include-screen"],
                cwd=ROOT,
                input=raw,
                capture_output=True,
                check=False,
                timeout=60,
            )
            self.assertTrue(
                _accept(result.returncode, result.stdout, result.stderr, raw, published[name]["study_identity"]),
                (name, result.returncode, result.stderr),
            )
            self.assertEqual(result.stdout.count(b"\n"), 1)
        self.assertFalse(_accept(0, b"", b"", published["mass-kg"]["intent_bytes"].encode("ascii"), published["mass-kg"]["study_identity"]))
        self.assertFalse(_accept(1, b"", b"SyntaxError\n", published["mass-kg"]["intent_bytes"].encode("ascii"), published["mass-kg"]["study_identity"]))

    def test_this_module_does_not_execute_markdown(self) -> None:
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name):
                self.assertNotIn(func.id, {"exec", "eval", "compile"})
            if isinstance(func, ast.Attribute) and func.attr == "run":
                self.assertFalse(any(keyword.arg == "shell" for keyword in node.keywords))

    def test_powershell_paste_is_not_run_on_this_host(self) -> None:
        if sys.platform != "win32" or os.environ.get("WSL_DISTRO_NAME"):
            self.skipTest("PowerShell 5.1 interactive paste is NOT_RUN on this host")
        self.skipTest("native Windows paste is left to the coordinator; this test does not execute Markdown")


if __name__ == "__main__":
    unittest.main()
