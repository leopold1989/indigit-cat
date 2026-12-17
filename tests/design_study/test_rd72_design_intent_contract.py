"""Design-intent input contract aligned with the landed stdin entry.

Markdown fences are read after an explicit CRLF/LF normalization. Schema
bytes, published example JSON, and stdin bytes stay raw. The two public
targets are sent to tools.qa.rd72_design_intent with a real subprocess.
Windows runs the pinned PowerShell example on stdin of a fixed
-NoProfile -NonInteractive -Command -. Paths and intent bytes stay outside
that command, and the execution policy is not changed. jsonschema is not
imported, and this file does not evaluate a general JSON Schema document.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "tools" / "qa" / "rd72" / "design-intent.schema.json"
DOC_PATH = ROOT / "tools" / "qa" / "rd72" / "DESIGN_INTENT.md"
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
ENTRY = ROOT / "tools" / "qa" / "rd72_design_intent.py"

KEYS = ("schema", "parameter", "target", "unit")
PROJECTION = (
    "original",
    "study_identity",
    "parameter",
    "affected_cases",
    "affected_case_count",
    "unchanged_case_count",
    "case_count",
    "estimated_rows",
    "estimated_runs",
    "estimated_replays",
    "estimated_invocations",
    "invocations_started",
    "newly_started",
    "old_batch_remainder",
    "further_runs_authorized",
    "results",
    "scientific_validation",
    "pilot_write_approved",
)
NOT_COPIED = ("definition", "proposal_study_id", "notes")
_INVALID_INTENT = (
    b'{"schema":"rd72-design-intent-review-1","status":"rejected","error":"invalid_intent"}\n'
)
_ENTRY_ARGV = ["-B", "-m", "tools.qa.rd72_design_intent", "--input"]


class ContractDocError(ValueError):
    """A required fenced block is missing or unclosed on the design-intent page."""


# PowerShell 5.1 drops quotes when this example is placed in -c / -Command text.
# The audited command is therefore the fixed token "-": the reviewed example
# bytes move on stdin, and paths move only through the environment. Command -
# needs a blank input line to submit the here-string statement; explicit exit
# preserves Python's exit code rather than PowerShell's boolean success code.
_AUDITED_POWERSHELL_COMMAND = "-"
_POWERSHELL_ARGV_TAIL = ("-NoProfile", "-NonInteractive", "-Command", _AUDITED_POWERSHELL_COMMAND)
_POWERSHELL_EXAMPLE_SHA256 = "6ae46c60673457c2bb51de838250399e873c31dd912fb2cef87a10519208310a"
_POWERSHELL_TRANSPORT_SUFFIX = b"\n\nexit $LASTEXITCODE\n"
_POWERSHELL_PAYLOAD_SHA256 = "6037a885fd4e035c81ef07562ba177a9f165e2da9680247b12d609a15b08262c"
_LEGAL_PATH_TAG = "证据 甲乙'丙 $;&()[]{}!`%^#=,+" + ('"丁' if sys.platform != "win32" else "")
_TRUSTED_POWERSHELL_SUFFIX = "\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
_REJECTED_POWERSHELL_ARGV = frozenset({
    "-executionpolicy",
    "bypass",
    "unrestricted",
    "-encodedcommand",
    "-file",
    "-c",
    "-enc",
    "wsl",
    "wsl.exe",
    "pwsh",
    "pwsh.exe",
    "invoke-expression",
    "iex",
})


def _trusted_powershell_executable(system_root: str) -> str:
    root = system_root.rstrip("\\")
    if not re.fullmatch(r"[A-Za-z]:\\(?:[A-Za-z0-9._-]+\\)*[A-Za-z0-9._-]+", root):
        raise ContractDocError("system root is not an explicit trusted path")
    for part in root.split("\\"):
        if part in {"", ".", ".."} or part.startswith("-"):
            raise ContractDocError("system root is not an explicit trusted path")
    return root + _TRUSTED_POWERSHELL_SUFFIX


def _audit_powershell_example(script: str) -> bytes:
    try:
        raw = script.encode("ascii")
    except UnicodeEncodeError as error:
        raise ContractDocError("powershell example is not the audited text") from error
    if hashlib.sha256(raw).hexdigest() != _POWERSHELL_EXAMPLE_SHA256:
        raise ContractDocError("powershell example is not the audited text")
    return raw


def _reject_relaxed_policy(argv: list[str]) -> None:
    if len(argv) != 5 or tuple(argv[1:]) != _POWERSHELL_ARGV_TAIL:
        raise ContractDocError("PowerShell command is not the audited text")
    executable = argv[0]
    if not executable.endswith(_TRUSTED_POWERSHELL_SUFFIX):
        raise ContractDocError("PowerShell executable is not the trusted path")
    lowered = executable.lower()
    if "pwsh" in lowered or "syswow64" in lowered or "wsl" in lowered:
        raise ContractDocError("PowerShell executable is not the trusted path")
    for part in argv:
        if part.lower() in _REJECTED_POWERSHELL_ARGV:
            raise ContractDocError("refusing relaxed or unsigned PowerShell launch")


def _audit_powershell_payload(payload: bytes) -> None:
    if hashlib.sha256(payload).hexdigest() != _POWERSHELL_PAYLOAD_SHA256:
        raise ContractDocError("PowerShell payload is not the audited transport")


def _powershell_launch_plan(
    script: str,
    system_root: str,
    *,
    out_dir: str,
    intent_file: str,
    input_path: str,
    intent_bytes: bytes,
) -> tuple[list[str], bytes, dict[str, str]]:
    payload = _audit_powershell_example(script) + _POWERSHELL_TRANSPORT_SUFFIX
    _audit_powershell_payload(payload)
    if type(intent_bytes) is not bytes:
        raise ContractDocError("intent bytes are not a byte channel")
    argv = [_trusted_powershell_executable(system_root), *_POWERSHELL_ARGV_TAIL]
    _reject_relaxed_policy(argv)
    channels = {
        "OUT_DIR": out_dir,
        "INTENT_FILE": intent_file,
        "INPUT_PATH": input_path,
    }
    for value in channels.values():
        if type(value) is not str or value == "":
            raise ContractDocError("handoff path is missing")
        for part in argv:
            if value in part:
                raise ContractDocError("handoff path was spliced into the command")
    encoded_argv = [part.encode("utf-8") for part in argv]
    if intent_bytes and (any(intent_bytes in part for part in encoded_argv) or intent_bytes in payload):
        raise ContractDocError("intent bytes were spliced into the command")
    return argv, payload, channels


def _normalize_newlines(text: str) -> str:
    """Text-layer newline form for Markdown structure. Not for schema or stdin bytes."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _fence(text: str, language: str) -> list[str]:
    normalized = _normalize_newlines(text)
    found = []
    needle = f"```{language}\n"
    closing = "\n```"
    cursor = 0
    while True:
        start = normalized.find(needle, cursor)
        if start < 0:
            return found
        body_at = start + len(needle)
        finish = normalized.find(closing, body_at)
        if finish < 0:
            raise ContractDocError(f"unclosed {language} fence in design-intent page")
        found.append(normalized[body_at:finish])
        cursor = finish + len(closing)


def _one_fence(text: str, language: str) -> str:
    found = _fence(text, language)
    if len(found) != 1:
        raise ContractDocError(
            f"design-intent page needs exactly one {language} fence, found {len(found)}"
        )
    return found[0]


def _between(text: str, start: str, end: str) -> str:
    normalized = _normalize_newlines(text)
    start_n = _normalize_newlines(start)
    end_n = _normalize_newlines(end)
    begin = normalized.find(start_n)
    if begin < 0:
        raise ContractDocError(f"missing marker {start_n!r} in design-intent page")
    begin += len(start_n)
    finish = normalized.find(end_n, begin)
    if finish < 0:
        raise ContractDocError(f"missing marker {end_n!r} in design-intent page")
    return normalized[begin:finish]


def _pairs(schema: dict) -> list[tuple[str, str]]:
    found = []
    for branch in schema["oneOf"]:
        found.append((
            branch["properties"]["parameter"]["const"],
            branch["properties"]["unit"]["const"],
        ))
    return found


def _target_chars_ok(schema: dict, text: str) -> bool:
    """Lexical rule for this contract's target string.

    JSON Schema pattern matching is an unanchored search. Python fullmatch is
    not that rule, and `$` is not treated as a complete-token anchor. This is
    not a jsonschema run.
    """
    spec = schema["properties"]["target"]
    if type(text) is not str:
        return False
    if not spec["minLength"] <= len(text) <= spec["maxLength"]:
        return False
    pattern = spec["pattern"]
    if "$" in pattern or r"\Z" in pattern or r"\z" in pattern:
        return False
    match = re.search(pattern, text)
    if match is None:
        return False
    return match.span() == (0, len(text))


class DesignIntentContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema_bytes = SCHEMA_PATH.read_bytes()
        cls.doc_bytes = DOC_PATH.read_bytes()
        cls.pilot_bytes = PILOT.read_bytes()
        cls.schema = json.loads(cls.schema_bytes)
        cls.doc = cls.doc_bytes.decode("utf-8")
        cls.check = json.loads(_one_fence(cls.doc, "json"))

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(SCHEMA_PATH.read_bytes(), self.schema_bytes)
        self.assertEqual(DOC_PATH.read_bytes(), self.doc_bytes)

    def test_schema_static_shape(self) -> None:
        schema = self.schema
        self.assertNotIn("jsonschema", sys.modules)
        self.assertFalse(self.schema_bytes.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(self.schema_bytes.isascii())
        self.assertEqual(json.loads(self.schema_bytes.replace(b"\n", b"\r\n")), schema)
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["title"], "rd72-design-intent-1")
        self.assertEqual(schema["type"], "object")
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(schema["minProperties"], 4)
        self.assertEqual(schema["maxProperties"], 4)
        self.assertEqual(schema["required"], list(KEYS))
        self.assertEqual(list(schema["properties"]), list(KEYS))
        for name in KEYS:
            self.assertEqual(schema["properties"][name]["type"], "string")
            self.assertNotIsInstance(schema["properties"][name]["type"], list)
        self.assertEqual(schema["properties"]["schema"]["const"], "rd72-design-intent-1")
        self.assertEqual(schema["properties"]["schema"]["pattern"], r"^rd72-design-intent-1(?![\s\S])")
        self.assertEqual(schema["properties"]["parameter"]["enum"], ["mass-kg", "drag-area-m2"])
        self.assertEqual(
            schema["properties"]["parameter"]["pattern"],
            r"^(?:mass-kg|drag-area-m2)(?![\s\S])",
        )
        self.assertEqual(schema["properties"]["unit"]["enum"], ["kg", "m^2"])
        self.assertEqual(schema["properties"]["unit"]["pattern"], r"^(?:kg|m\^2)(?![\s\S])")
        target = schema["properties"]["target"]
        self.assertEqual(target["pattern"], r"^[0-9]+(?:\.[0-9]+)?(?![\s\S])")
        self.assertNotIn(r"\d", target["pattern"])
        self.assertNotIn("$", target["pattern"])
        self.assertNotIn(r"\Z", target["pattern"])
        self.assertNotIn(r"\z", target["pattern"])
        for name in KEYS:
            self.assertNotIn("$", schema["properties"][name]["pattern"], name)
            self.assertIn(r"(?![\s\S])", schema["properties"][name]["pattern"], name)
        self.assertEqual(target["minLength"], 1)
        self.assertEqual(target["maxLength"], 64)
        self.assertEqual(_pairs(schema), [("mass-kg", "kg"), ("drag-area-m2", "m^2")])
        self.assertEqual(schema["x-rd72"]["pairs"], [
            {"parameter": "mass-kg", "unit": "kg"},
            {"parameter": "drag-area-m2", "unit": "m^2"},
        ])
        meta = schema["x-rd72"]
        self.assertEqual(meta["pattern_end"], r"(?![\s\S])")
        self.assertIn("final LF", meta["pattern_end_reason"])
        self.assertIn("jsonschema", meta["pattern_end_reason"])
        self.assertEqual(meta["package_not_used"], "jsonschema")
        self.assertIs(meta["no_general_interpreter"], True)
        self.assertEqual(meta["distinct_from"], ["answer-protocol", "guessed-power", "solver-run"])
        self.assertEqual(meta["third_party"], "none")
        for phrase in (
            "unknown keys",
            "target type other than string",
            "unit mismatched to parameter",
            "newline inside target",
            "non-ASCII digits",
        ):
            self.assertIn(phrase, meta["rejects"], phrase)
        deferred = " ".join(meta["deferred_to_host"])
        for phrase in ("4096", "duplicate keys", "identity", "decimal", "range", "permission", "trailing LF", "CRLF"):
            self.assertIn(phrase, deferred, phrase)
        self.assertNotIn("$ref", json.dumps(schema["properties"]))
        self.assertNotIn("rd72-answer", json.dumps(schema))
        self.assertNotIn("solver", schema["title"])

    def test_target_lexicon_and_two_example_fields(self) -> None:
        schema = self.schema
        raw_examples = schema["x-rd72"]["example_bytes"]
        self.assertEqual(len(raw_examples), 2)
        self.assertEqual(len(schema["examples"]), 2)
        for raw, parsed in zip(raw_examples, schema["examples"]):
            self.assertIsInstance(raw, str)
            self.assertFalse(raw.endswith("\n"))
            self.assertFalse(raw.endswith("\r"))
            self.assertNotIn("\n", raw)
            self.assertEqual(json.loads(raw), parsed)
            self.assertEqual(list(parsed), list(KEYS))
            self.assertEqual(parsed["schema"], "rd72-design-intent-1")
            self.assertIn((parsed["parameter"], parsed["unit"]), _pairs(schema))
            self.assertTrue(_target_chars_ok(schema, parsed["target"]))
            self.assertIn(raw, self.doc)
        self.assertEqual(raw_examples[0], schema["x-rd72"]["example_bytes"][0])
        self.assertEqual(json.loads(raw_examples[0])["target"], "1540")
        self.assertEqual(json.loads(raw_examples[0])["parameter"], "mass-kg")
        self.assertEqual(json.loads(raw_examples[0])["unit"], "kg")
        self.assertEqual(json.loads(raw_examples[1])["target"], "0.61")
        self.assertEqual(json.loads(raw_examples[1])["parameter"], "drag-area-m2")
        self.assertEqual(json.loads(raw_examples[1])["unit"], "m^2")
        self.assertNotIn(("mass-kg", "m^2"), _pairs(schema))
        self.assertNotIn(("drag-area-m2", "kg"), _pairs(schema))
        self.assertNotIn("KG", schema["properties"]["unit"]["enum"])
        self.assertNotIn("M^2", schema["properties"]["unit"]["enum"])
        accepted = ("0", "1540", "0.61", "1540.0", "00.61", "1" * 64)
        rejected = (
            "",
            "1" * 65,
            "1540\n",
            "1540\r",
            "1540\r\n",
            "1540 ",
            "+1540",
            "-1",
            "1e2",
            "1E2",
            "1.",
            ".61",
            "true",
            "１５４０",
            "1540.0\n",
            "１５４０".replace("１", "1"),
        )
        for token in accepted:
            self.assertTrue(_target_chars_ok(schema, token), token)
        for token in rejected:
            self.assertFalse(_target_chars_ok(schema, token), token)
        dollar = r"^[0-9]+(?:\.[0-9]+)?$"
        self.assertIsNotNone(re.search(dollar, "1540\n"))
        pattern = schema["properties"]["target"]["pattern"]
        self.assertIsNone(re.search(pattern, "1540\n"))
        self.assertIsNone(re.search(pattern, "1540\r"))
        self.assertIsNone(re.search(pattern, "1540\r\n"))
        self.assertEqual(re.search(pattern, "1540").span(), (0, 4))
        self.assertIs(type(json.loads("1540")), int)
        self.assertIs(type(json.loads("true")), bool)
        self.assertEqual(schema["properties"]["target"]["type"], "string")

    def test_page_states_stop_cases_and_local_boundary(self) -> None:
        doc = self.doc
        self.assertFalse(self.doc_bytes.startswith(b"\xef\xbb\xbf"))
        for phrase in (
            "信息不足",
            "模糊相对变化",
            "混合单位",
            "不造默认值",
            "不产生工具调用",
            "rd72-design-intent-review-1",
            "proposed",
            "intent_sha256",
            "invalid_arguments",
            "invalid_intent",
            "rejected_proposal",
            "input_io",
            "unvalidated",
            "NOT_RUN",
            "4096",
            "8192",
            "不要把不可信 JSON 拼进命令",
            "不复制完整 `definition`",
            "不是功率或能耗结论",
            "真实 subprocess",
            "不用 WSL",
            "原始字节",
            "字符串内部",
            r"(?![\s\S])",
            "jsonschema",
            "答题协议",
            "猜测功率",
            "求解器",
        ):
            self.assertIn(phrase, doc, phrase)
        for field in PROJECTION:
            self.assertIn(f"`{field}`", doc)
        for name in NOT_COPIED:
            self.assertIn(name, doc)
        self.assertIn(
            '{"schema":"rd72-design-intent-review-1","status":"rejected","error":"invalid_intent"}',
            doc,
        )
        for banned in ("/data1", "D:/", "D:\\", "C:/Users", "SKSJPT"):
            self.assertNotIn(banned, doc)
        self.assertIn(r"C:\Python312\python.exe", doc)
        self.assertIn("3.12.6", doc)
        self.assertNotIn("Set-ExecutionPolicy", doc)
        self.assertNotIn("shell=True", doc)
        self.assertNotIn("PYTHONUTF8=", doc)
        self.assertNotIn("本分支的测试不调用该模块", doc)

    def test_handoff_programs_are_ascii_and_do_not_use_dash_c(self) -> None:
        powershell = _fence(self.doc, "powershell")
        shells = _fence(self.doc, "sh")
        self.assertEqual(len(powershell), 1)
        self.assertEqual(len(shells), 1)
        self.assertNotIn("-c", powershell[0])
        self.assertNotIn("-c", shells[0])
        self.assertNotIn(">", powershell[0])
        self.assertNotIn(">", shells[0])
        self.assertNotIn("Out-File", powershell[0])
        self.assertNotIn("Out-File", shells[0])
        left = _between(powershell[0], "@'\n", "\n'@")
        right = _between(shells[0], "<<'PY'\n", "\nPY")
        self.assertEqual(left, right)
        self.assertTrue(left.isascii())
        compile(left, "<handoff>", "exec")
        for token in ("read_bytes", "input=data", "tools.qa.rd72_design_intent", "4096", "xb"):
            self.assertIn(token, left)
        for token in ("json.dumps", "text=True", "shell=", "rd72_proposal", "-c", "encoding=", "endswith"):
            self.assertNotIn(token, left)
        self.assertIn("$capture | & $py -B -", powershell[0])
        self.assertIn("python -B - <<'PY'", shells[0])
        self.assertNotIn("wsl", shells[0].lower())
        self.assertNotIn("Python312", shells[0])

    def test_lf_and_crlf_file_bytes_have_the_same_fences(self) -> None:
        lf = self.doc_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        crlf = lf.replace(b"\n", b"\r\n")
        self.assertNotIn(b"\r\n", lf)
        self.assertIn(b"\r\n", crlf)
        self.assertNotEqual(lf, crlf)
        with tempfile.TemporaryDirectory() as tmp:
            lf_path = Path(tmp) / "lf.md"
            crlf_path = Path(tmp) / "crlf.md"
            lf_path.write_bytes(lf)
            crlf_path.write_bytes(crlf)
            lf_text = lf_path.read_bytes().decode("utf-8")
            crlf_text = crlf_path.read_bytes().decode("utf-8")
        self.assertIn("\r\n", crlf_text)
        try:
            parsed = json.loads(_one_fence(crlf_text, "json"))
        except IndexError as error:
            self.fail(f"CRLF fence read raised IndexError: {error}")
        self.assertEqual(parsed, json.loads(_one_fence(lf_text, "json")))
        self.assertEqual(parsed, self.check)
        for language in ("json", "text", "powershell", "sh"):
            self.assertEqual(_fence(lf_text, language), _fence(crlf_text, language), language)
        self.assertEqual(
            _between(_one_fence(crlf_text, "sh"), "<<'PY'\n", "\nPY"),
            _between(_one_fence(lf_text, "sh"), "<<'PY'\n", "\nPY"),
        )
        self.assertEqual(json.loads(self.schema_bytes), self.schema)

    def test_missing_fence_reports_contract_doc_error(self) -> None:
        with self.assertRaises(ContractDocError) as raised:
            _one_fence("no fenced json here\n", "json")
        self.assertIn("json", str(raised.exception))
        self.assertNotIsInstance(raised.exception, IndexError)
        with self.assertRaises(ContractDocError) as raised:
            _fence("```json\n{\"a\": 1}", "json")
        self.assertIn("unclosed", str(raised.exception))
        crlf = "```text\r\nonly text\r\n```\r\n"
        with self.assertRaises(ContractDocError) as raised:
            _one_fence(crlf, "json")
        self.assertIn("json", str(raised.exception))
        with self.assertRaises(ContractDocError) as raised:
            _between("no markers", "@'\n", "\n'@")
        self.assertIn("missing marker", str(raised.exception))

    def test_handoff_forwards_original_bytes(self) -> None:
        self.assertTrue(ENTRY.is_file())
        self.assertIsNotNone(importlib.util.find_spec("tools.qa.rd72_design_intent"))
        body = _between(_one_fence(self.doc, "sh"), "<<'PY'\n", "\nPY")
        good = self.schema["x-rd72"]["example_bytes"][0].encode("ascii")
        code, calls, created = self._run_body(body, good)
        self.assertEqual(code, 0)
        self.assertTrue(created)
        self.assertEqual(len(calls), 1)
        argv, kwargs = calls[0]
        self.assertEqual(argv[1:], [*_ENTRY_ARGV, str(PILOT)])
        self.assertEqual(kwargs["input"], good)
        self.assertIs(kwargs.get("shell", False), False)
        joined = b" ".join(item.encode() if isinstance(item, str) else item for item in argv)
        self.assertNotIn(good, joined)
        for extra in (b"\n", b"\r\n", b"\r\n\n", b" "):
            sent = good + extra
            code, calls, created = self._run_body(body, sent)
            self.assertEqual(code, 0, extra)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1]["input"], sent)
            self.assertIs(calls[0][1].get("shell", False), False)
            self.assertTrue(created)
        internal = good.replace(b'"target":"1540"', b'"target":"1540\\n"')
        code, calls, created = self._run_body(body, internal)
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][1]["input"], internal)
        for bad in (
            b"\xef\xbb\xbf" + good,
            b"",
            b"{" + (b" " * 4096),
        ):
            code, calls, created = self._run_body(body, bad)
            self.assertEqual(code, 2, bad[:20])
            self.assertEqual(calls, [])
            self.assertFalse(created)
        code, calls, created = self._run_body(body, good, out_exists=True)
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])
        self.assertTrue(created)

    def test_real_entry_checks_sha_and_impact(self) -> None:
        self.assertTrue(ENTRY.is_file())
        self.assertIsNotNone(importlib.util.find_spec("tools.qa.rd72_design_intent"))
        for item, raw in self._public_targets():
            canonical = self._run_entry(raw)
            self.assertEqual(canonical.returncode, 0, canonical.stderr)
            self._assert_entry_stdout(canonical.stdout, canonical.stderr, raw, item)
            for suffix in (b"\n", b"\r\n", b"\r\n\n"):
                sent = raw + suffix
                result = self._run_entry(sent)
                self.assertEqual(result.returncode, 0, result.stderr)
                self._assert_entry_stdout(result.stdout, result.stderr, sent, item)
                self.assertNotEqual(result.stdout, canonical.stdout)
            published = item["intent_bytes"].encode("ascii")
            target = json.loads(published)["target"].encode("ascii")
            internal = published.replace(b'"target":"' + target + b'"', b'"target":"' + target + b'\\n"')
            self.assertEqual(json.loads(internal)["target"], target.decode("ascii") + "\n")
            rejected = self._run_entry(internal)
            self.assertEqual(rejected.returncode, 2, rejected.stderr)
            self.assertEqual(rejected.stdout, b"")
            self.assertEqual(rejected.stderr, _INVALID_INTENT)

    def test_posix_handoff_runs_real_entry_on_posix_host(self) -> None:
        if sys.platform == "win32":
            self.skipTest("POSIX handoff is NOT_RUN on Windows")
        script = _one_fence(self.doc, "sh")
        self.assertNotIn("powershell", script.lower())
        self.assertNotIn("wsl", script.lower())
        self.assertNotIn("Python312", script)
        for item, raw in self._public_targets():
            for suffix in (b"", b"\n", b"\r\n"):
                sent = raw + suffix
                code, stdout, stderr = self._run_saved_script(["sh"], script, "handoff.sh", sent)
                self.assertEqual(code, 0, stderr)
                self._assert_entry_stdout(stdout, stderr, sent, item)

    def test_powershell_launch_argv_excludes_policy_paths_and_intent_bytes(self) -> None:
        script = _one_fence(self.doc, "powershell")
        payload = _audit_powershell_example(script)
        self.assertEqual(hashlib.sha256(payload).hexdigest(), _POWERSHELL_EXAMPLE_SHA256)
        for token in (
            "ExecutionPolicy",
            "Bypass",
            "EncodedCommand",
            "Invoke-Expression",
            "wsl",
            ".ps1",
            "shell=True",
            "eval(",
        ):
            self.assertNotIn(token, payload.decode("ascii"))
        legacy = [
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
        ]
        with patch("subprocess.run", lambda *args, **kwargs: self.fail("legacy launch was called")):
            with self.assertRaises(ContractDocError):
                _reject_relaxed_policy(legacy)
            with self.assertRaises(ContractDocError):
                _trusted_powershell_executable(r'C:\Windows" -ExecutionPolicy Bypass')
            with self.assertRaises(ContractDocError):
                _trusted_powershell_executable(r"C:\Windows\..\System32")
        expected = [
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "-",
        ]
        # These characters are deliberately not filesystem names on Windows.
        # A pure launch plan must still keep them entirely in the path channel.
        tag = "证据 甲\"乙'丙<>|?* $;&()[]{}!`%^"
        recorded = []
        sent_seen = []
        for index, (_, raw) in enumerate(self._public_targets()):
            for suffix_index, suffix in enumerate((b"", b"\n", b"\r\n")):
                sent = raw + suffix
                folder = f"C:\\case-{index}-{suffix_index}\\{tag}"
                recorded.append(_powershell_launch_plan(
                    script,
                    r"C:\Windows",
                    out_dir=folder + "\\out",
                    intent_file=folder + "\\intent.json",
                    input_path=folder + "\\pilot.json",
                    intent_bytes=sent,
                ))
                sent_seen.append(sent)
        self.assertEqual(len(recorded), 6)
        for (argv, actual_payload, channels), sent in zip(recorded, sent_seen, strict=True):
            self.assertEqual(argv, expected)
            self.assertEqual(actual_payload, payload + b"\n\nexit $LASTEXITCODE\n")
            self.assertEqual(hashlib.sha256(actual_payload).hexdigest(), _POWERSHELL_PAYLOAD_SHA256)
            for key in ("OUT_DIR", "INTENT_FILE", "INPUT_PATH"):
                value = channels[key]
                self.assertNotEqual(value, "")
                for part in argv:
                    self.assertNotIn(value, part)
                self.assertIn(tag, value)
                self.assertNotIn(value.encode("utf-8"), actual_payload)
            self.assertNotIn(sent, actual_payload)
            for part in argv:
                self.assertNotIn(sent, part.encode("utf-8"))
                self.assertNotIn("证据", part)
                self.assertNotIn('"', part)
                self.assertNotIn("'", part)

    def test_powershell_document_drift_and_appended_commands_fail_closed(self) -> None:
        script = _one_fence(self.doc, "powershell")
        _audit_powershell_example(script)
        mutations = (
            script + "\nGet-Date",
            script + "\nRemove-Item -LiteralPath $env:OUT_DIR -Recurse -Force",
            "Set-ExecutionPolicy -Scope Process Bypass\n" + script,
            script.replace("$capture | & $py -B -", "$capture | & $py -B -; Get-Command", 1),
            script.replace("4096", "4097", 1),
            script[:-1],
            script + "\n",
            script.replace("\n", "\r\n"),
        )
        started = []

        def capture(*args, **kwargs):
            started.append(args)
            raise AssertionError("PowerShell was started")

        channels = {
            "out_dir": "D:\\证据 目录",
            "intent_file": "D:\\证据 目录\\intent.json",
            "input_path": "D:\\证据 目录\\pilot.json",
            "intent_bytes": b'{"schema":"rd72-design-intent-1"}',
        }
        with patch("subprocess.run", capture):
            for bad in mutations:
                with self.assertRaises(ContractDocError):
                    _powershell_launch_plan(bad, r"C:\Windows", **channels)
                with self.assertRaises(ContractDocError):
                    self._run_powershell_handoff(bad, channels["intent_bytes"], r"C:\Windows")
        self.assertEqual(started, [])

    def test_powershell_transport_drift_fails_closed(self) -> None:
        raw = _audit_powershell_example(_one_fence(self.doc, "powershell"))
        payload = raw + _POWERSHELL_TRANSPORT_SUFFIX
        _audit_powershell_payload(payload)
        for bad in (
            raw,
            raw + b"\n",
            raw + b"\n\n",
            payload[:-1],
            payload + b"\nGet-Date\n",
            payload.replace(b"exit $LASTEXITCODE", b"exit 0"),
            payload.replace(b"\n", b"\r\n"),
        ):
            with self.assertRaises(ContractDocError):
                _audit_powershell_payload(bad)
        for suffix in (b"\n\n", b"\n\nexit 0\n", _POWERSHELL_TRANSPORT_SUFFIX + b"Get-Date\n"):
            with patch(__name__ + "._POWERSHELL_TRANSPORT_SUFFIX", suffix):
                with self.assertRaises(ContractDocError):
                    _powershell_launch_plan(
                        _one_fence(self.doc, "powershell"), r"C:\Windows",
                        out_dir="C:\\out", intent_file="C:\\intent.json",
                        input_path="C:\\pilot.json", intent_bytes=b"{}",
                    )

    def test_special_paths_and_evidence_reuse_do_not_overwrite(self) -> None:
        body = _between(_one_fence(self.doc, "sh"), "<<'PY'\n", "\nPY")
        tag = _LEGAL_PATH_TAG
        good = self.schema["x-rd72"]["example_bytes"][0].encode("ascii")
        code, calls, created = self._run_body(body, good, path_tag=tag, input_name="pilot.json")
        self.assertEqual(code, 0)
        self.assertTrue(created)
        argv, kwargs = calls[0]
        self.assertIs(kwargs.get("shell", False), False)
        self.assertIsInstance(argv, list)
        input_path = argv[-1]
        self.assertEqual(input_path, self._handoff_channels["INPUT_PATH"])
        self.assertIn(tag, input_path)
        self.assertEqual(argv.count(input_path), 1)
        joined = b"\0".join(part.encode() for part in argv)
        self.assertNotIn(good, joined)
        script = _one_fence(self.doc, "powershell")
        plan_argv, payload, plan_channels = _powershell_launch_plan(
            script,
            r"C:\Windows",
            out_dir=self._handoff_channels["OUT_DIR"],
            intent_file=self._handoff_channels["INTENT_FILE"],
            input_path=input_path,
            intent_bytes=good,
        )
        self.assertEqual(
            plan_argv,
            [
                r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "-",
            ],
        )
        self.assertEqual(plan_channels["INPUT_PATH"], input_path)
        for value in self._handoff_channels.values():
            for part in plan_argv:
                self.assertNotIn(value, part)
            self.assertNotIn(value.encode(), payload)
        self.assertNotIn(good, payload)
        prior = {"review.stdout": b"old-stdout", "review.stderr": b"old-stderr"}
        code, calls, created = self._run_body(
            body,
            good,
            out_exists=True,
            path_tag=tag,
            prior=prior,
        )
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])
        self.assertTrue(created)

    def test_powershell_handoff_runs_only_on_native_windows(self) -> None:
        if sys.platform != "win32":
            self.skipTest("PowerShell 5.1 handoff is NOT_RUN on this host")
        if os.environ.get("WSL_DISTRO_NAME") or os.environ.get("WSL_INTEROP"):
            self.fail("refusing to run the PowerShell handoff through WSL")
        script = _one_fence(self.doc, "powershell")
        py = Path(r"C:\Python312\python.exe")
        if not py.is_file():
            self.skipTest(r"C:\Python312\python.exe is NOT_RUN on this host")
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        powershell = Path(_trusted_powershell_executable(system_root))
        if not powershell.is_file():
            self.skipTest("Windows PowerShell 5.1 is NOT_RUN on this host")
        for item, raw in self._public_targets():
            for suffix in (b"", b"\n", b"\r\n"):
                sent = raw + suffix
                with tempfile.TemporaryDirectory() as tmp:
                    directory = Path(tmp) / _LEGAL_PATH_TAG
                    directory.mkdir()
                    code, stdout, stderr = self._run_powershell_handoff(
                        script, sent, system_root, directory=directory, input_name="pilot.json",
                    )
                self.assertEqual(code, 0, stderr)
                self._assert_entry_stdout(stdout, stderr, sent, item)
                direct = self._run_entry(sent)
                self.assertEqual(direct.returncode, code)
                self.assertEqual(stdout, direct.stdout)
                self.assertEqual(stderr, direct.stderr)
        raw = self._public_targets()[0][1]
        invalid = raw.replace(b'"target":"1540"', b'"target":"1540\\n"')
        code, stdout, stderr = self._run_powershell_handoff(script, invalid, system_root)
        direct = self._run_entry(invalid)
        self.assertEqual(code, 2)
        self.assertEqual(code, direct.returncode)
        self.assertEqual(stdout, direct.stdout)
        self.assertEqual(stderr, direct.stderr)
        self.assertEqual(stdout, b"")
        self.assertEqual(stderr, _INVALID_INTENT)
        for bad in (b"", b"\xef\xbb\xbf" + raw, b"{" + b" " * 4096):
            code, stdout, stderr = self._run_powershell_handoff(
                script, bad, system_root, expect_output=False,
            )
            self.assertEqual(code, 2)
            self.assertEqual(stdout, b"")
            self.assertEqual(stderr, b"")
        kept = b"kept-review-stdout"
        code, stdout, stderr = self._run_powershell_handoff(
            script,
            self._public_targets()[0][1],
            system_root,
            reuse_stdout=kept,
        )
        self.assertEqual(code, 2)
        self.assertEqual(stdout, kept)
        self.assertEqual(stderr, b"keep-stderr")

    def test_missing_handoff_outputs_are_readable_failures_even_on_exit_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            proc = subprocess.CompletedProcess([], 0, b"outer-stdout", b"outer-stderr")
            for name in (None, "review.stdout", "review.stderr"):
                with self.subTest(present=name):
                    if name is not None:
                        (out / name).write_bytes(b"")
                    with self.assertRaises(AssertionError) as raised:
                        self._read_handoff_streams(proc, out)
                    message = str(raised.exception)
                    for expected in ("missing handoff output", "wrapper exit 0", "outer-stdout", "outer-stderr"):
                        self.assertIn(expected, message)
                    if name is not None:
                        (out / name).unlink()

    def test_example_narrative_matches_propose(self) -> None:
        check = self.check
        self.assertEqual(check["schema"], "rd72-design-intent-example-check-1")
        self.assertEqual(check["frozen"]["study_id"], "planning_comparison_1216")
        self.assertEqual(check["frozen"]["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(check["frozen"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(len(check["examples"]), 2)
        seen = set()
        for item in check["examples"]:
            raw = item["intent_bytes"]
            self.assertEqual(hashlib.sha256(raw.encode("ascii")).hexdigest(), item["intent_sha256"])
            self.assertNotIn("\n", raw)
            intent = json.loads(raw)
            self.assertEqual(list(intent), list(KEYS))
            flag = "mass_kg" if intent["parameter"] == "mass-kg" else "drag_area_m2"
            payload = propose(PILOT, **{flag: intent["target"]})
            seen.add(intent["parameter"])
            self.assertEqual(payload["original"]["study_id"], check["frozen"]["study_id"])
            self.assertEqual(payload["original"]["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(payload["original"]["source_sha256"], EXPECTED_SHA256)
            self.assertEqual(payload["study_identity"], item["study_identity"])
            self.assertNotEqual(payload["study_identity"], EXPECTED_IDENTITY)
            parameter = payload["parameter"]
            self.assertEqual(parameter["name"], item["parameter_name"])
            self.assertEqual(parameter["unit"], item["unit"])
            self.assertEqual(parameter["candidate_id"], item["candidate_id"])
            self.assertEqual(parameter["absolute_target"], item["absolute_target"])
            self.assertEqual(parameter["previous_override"], item["previous_override"])
            self.assertEqual(parameter["baseline"], item["baseline"])
            self.assertEqual(parameter["source"], "assumed")
            self.assertEqual(parameter["calibration_status"], "unvalidated")
            self.assertEqual(item["source"], "assumed")
            self.assertEqual(item["calibration_status"], "unvalidated")
            for key in (
                "affected_case_count",
                "unchanged_case_count",
                "case_count",
                "estimated_rows",
                "estimated_runs",
                "estimated_replays",
                "estimated_invocations",
                "invocations_started",
                "newly_started",
                "old_batch_remainder",
                "further_runs_authorized",
                "results",
                "scientific_validation",
                "pilot_write_approved",
            ):
                self.assertEqual(payload[key], item[key], key)
            self.assertEqual(item["affected_case_count"], 4)
            self.assertEqual(item["unchanged_case_count"], 8)
            self.assertEqual(item["case_count"], 12)
            self.assertEqual(item["estimated_rows"], 48)
            self.assertEqual(item["invocations_started"], 0)
            self.assertEqual(item["newly_started"], 0)
            self.assertFalse(item["further_runs_authorized"])
            self.assertEqual(item["results"], "unknown")
            self.assertEqual(item["scientific_validation"], "unvalidated")
            self.assertFalse(item["pilot_write_approved"])
            self.assertNotIn("definition", item)
            self.assertNotIn("absolute_reduction", item)
            self.assertNotIn("relative_reduction", item)
            rows = []
            for case in payload["affected_cases"]:
                self.assertNotEqual(case["before_case_id"], case["after_case_id"])
                self.assertNotEqual(case["before"], case["after"])
                rows.append({
                    "after": case["after"],
                    "after_case_id": case["after_case_id"],
                    "before": case["before"],
                    "before_case_id": case["before_case_id"],
                    "candidate_id": case["candidate_id"],
                    "option": case["option"],
                    "scenario_id": case["scenario_id"],
                    "unit": case["unit"],
                })
            self.assertEqual(rows, item["affected_cases"])
            for name in NOT_COPIED:
                self.assertNotIn(name, item)
            self.assertNotIn("input", item)
        self.assertEqual(seen, {"mass-kg", "drag-area-m2"})

    def _public_targets(self):
        found = []
        for item in self.check["examples"]:
            raw = item["intent_bytes"].encode("ascii")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), item["intent_sha256"])
            found.append((item, raw))
        self.assertEqual(len(found), 2)
        return found

    def _run_entry(self, raw: bytes) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, *_ENTRY_ARGV, os.fspath(PILOT)],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=ROOT,
            shell=False,
            check=False,
            timeout=60,
        )

    def _assert_entry_stdout(self, stdout: bytes, stderr: bytes, sent: bytes, item: dict) -> None:
        self.assertEqual(stderr, b"")
        self.assertTrue(stdout.isascii())
        self.assertTrue(stdout.endswith(b"\n"))
        self.assertEqual(stdout.count(b"\n"), 1)
        payload = json.loads(stdout.decode("ascii"))
        digest = hashlib.sha256(sent).hexdigest()
        self.assertEqual(payload["intent_sha256"], digest)
        self.assertIn(digest.encode("ascii"), stdout)
        self.assertEqual(payload["status"], "proposed")
        self.assertEqual(payload["schema"], "rd72-design-intent-review-1")
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertEqual(payload["affected_cases"], item["affected_cases"])
        self.assertEqual(payload["study_identity"], item["study_identity"])
        for key in (
            "affected_case_count",
            "unchanged_case_count",
            "case_count",
            "estimated_rows",
            "estimated_runs",
            "estimated_replays",
            "estimated_invocations",
            "invocations_started",
            "newly_started",
            "old_batch_remainder",
            "further_runs_authorized",
            "results",
            "scientific_validation",
            "pilot_write_approved",
        ):
            self.assertEqual(payload[key], item[key], key)
        self.assertEqual(payload["parameter"]["name"], item["parameter_name"])
        self.assertEqual(payload["parameter"]["unit"], item["unit"])
        self.assertEqual(payload["parameter"]["candidate_id"], item["candidate_id"])
        self.assertEqual(payload["parameter"]["absolute_target"], item["absolute_target"])
        self.assertEqual(payload["parameter"]["baseline"], item["baseline"])
        self.assertEqual(payload["parameter"]["previous_override"], item["previous_override"])
        self.assertEqual(payload["original"]["study_id"], self.check["frozen"]["study_id"])
        self.assertEqual(payload["original"]["study_identity"], self.check["frozen"]["study_identity"])
        self.assertEqual(payload["original"]["source_sha256"], self.check["frozen"]["source_sha256"])
        for case in item["affected_cases"]:
            self.assertIn(case["before_case_id"].encode("ascii"), stdout)
            self.assertIn(case["after_case_id"].encode("ascii"), stdout)
        published = item["intent_bytes"].encode("ascii")
        if sent == published:
            self.assertEqual(digest, item["intent_sha256"])
        else:
            self.assertNotEqual(digest, item["intent_sha256"])

    def _run_saved_script(self, argv: list[str], script: str, script_name: str, sent: bytes):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            intent = root / "intent.json"
            intent.write_bytes(sent)
            out = root / "out"
            program = root / script_name
            program.write_bytes(script.encode("ascii"))
            env = os.environ.copy()
            env["OUT_DIR"] = str(out)
            env["INTENT_FILE"] = str(intent)
            env["INPUT_PATH"] = str(PILOT)
            proc = subprocess.run(
                [*argv, str(program)],
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                check=False,
                timeout=60,
            )
            self.assertEqual(intent.read_bytes(), sent)
            stdout, stderr = self._read_handoff_streams(proc, out)
            return proc.returncode, stdout, stderr

    def _read_handoff_streams(self, proc: subprocess.CompletedProcess[bytes], out: Path):
        missing = [name for name in ("review.stdout", "review.stderr") if not (out / name).is_file()]
        self.assertFalse(
            missing,
            f"missing handoff output: {missing}; wrapper exit {proc.returncode}\n"
            f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}",
        )
        return (out / "review.stdout").read_bytes(), (out / "review.stderr").read_bytes()

    def _run_powershell_handoff(
        self,
        script: str,
        sent: bytes,
        system_root: str,
        *,
        directory: Path | None = None,
        reuse_stdout: bytes | None = None,
        input_name: str | None = None,
        expect_output: bool = True,
    ):
        _audit_powershell_example(script)

        def run_in(root: Path):
            intent = root / "intent.json"
            intent.write_bytes(sent)
            out = root / "out"
            input_path = PILOT
            if input_name is not None:
                input_path = root / input_name
                input_path.write_bytes(self.pilot_bytes)
            if reuse_stdout is not None:
                out.mkdir()
                (out / "review.stdout").write_bytes(reuse_stdout)
                (out / "review.stderr").write_bytes(b"keep-stderr")
            argv, payload, channels = _powershell_launch_plan(
                script,
                system_root,
                out_dir=str(out),
                intent_file=str(intent),
                input_path=str(input_path),
                intent_bytes=sent,
            )
            env = os.environ.copy()
            env.update(channels)
            proc = subprocess.run(
                argv,
                input=payload,
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                check=False,
                timeout=60,
            )
            self.assertEqual(intent.read_bytes(), sent)
            self.assertEqual(input_path.read_bytes(), self.pilot_bytes)
            self.assertEqual(list(root.rglob("*.ps1")), [])
            if reuse_stdout is not None:
                stdout, stderr = self._read_handoff_streams(proc, out)
                self.assertEqual(stdout, reuse_stdout)
                self.assertEqual(stderr, b"keep-stderr")
                self.assertEqual(proc.returncode, 2)
            elif not expect_output:
                self.assertFalse(out.exists(), "rejected preflight created an output directory")
                return proc.returncode, proc.stdout, proc.stderr
            else:
                stdout, stderr = self._read_handoff_streams(proc, out)
            self.assertEqual(proc.stdout, b"")
            self.assertEqual(proc.stderr, b"")
            return proc.returncode, stdout, stderr

        if directory is None:
            with tempfile.TemporaryDirectory() as tmp:
                return run_in(Path(tmp))
        return run_in(directory)

    def _run_body(
        self,
        body: str,
        intent_bytes: bytes,
        *,
        out_exists: bool = False,
        path_tag: str = "",
        input_name: str | None = None,
        prior: dict[str, bytes] | None = None,
    ):
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))
            proc = type("Proc", (), {})()
            proc.returncode = 0
            proc.stdout = b"{}\n"
            proc.stderr = b""
            return proc

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / path_tag if path_tag else Path(tmp)
            root.mkdir(parents=True, exist_ok=True)
            intent = root / "intent.json"
            intent.write_bytes(intent_bytes)
            out = root / "out"
            if input_name is None:
                input_path = str(PILOT)
            else:
                copied = root / input_name
                copied.write_bytes(self.pilot_bytes)
                input_path = str(copied)
            if out_exists:
                out.mkdir()
                (out / "marker").write_bytes(b"keep")
                for name, data in (prior or {}).items():
                    (out / name).write_bytes(data)
            env = {
                "OUT_DIR": str(out),
                "INTENT_FILE": str(intent),
                "INPUT_PATH": input_path,
            }
            with patch.dict(os.environ, env), patch("subprocess.run", fake_run):
                try:
                    exec(compile(body, "<handoff>", "exec"), {"__name__": "__handoff__"})
                except SystemExit as error:
                    code = error.code
                else:
                    self.fail("handoff returned without SystemExit")
            self.assertEqual(intent.read_bytes(), intent_bytes)
            if out_exists:
                self.assertEqual((out / "marker").read_bytes(), b"keep")
                for name, data in (prior or {}).items():
                    self.assertEqual((out / name).read_bytes(), data)
            self._handoff_channels = env
            return code, calls, out.exists()


if __name__ == "__main__":
    unittest.main()
