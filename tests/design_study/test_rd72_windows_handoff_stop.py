"""Run the published Windows handoff blocks; use only synthetic study records."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import unittest

from tests.design_study.test_rd72_answer_request import fill_request
from tests.design_study.test_road_load import create_study


ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "tools/qa/rd72/MODEL_HANDOFF.md"
PS = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
PYTHON = Path("C:/Python312/python.exe")
AUDIT = '''import json, os, sys
def observe(event, args):
    if event == "subprocess.Popen":
        with open(os.environ["RD72_WINDOWS_AUDIT"], "a", encoding="utf-8") as handle:
            handle.write(json.dumps(args[1]) + "\\n")
sys.addaudithook(observe)
'''


def windows_blocks():
    return re.findall(r"```powershell\n(.*?)```", DOC.read_text(encoding="utf-8"), re.S)


def inventory(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


class WindowsHandoffStaticTests(unittest.TestCase):
    def test_each_paste_is_one_scoped_fail_stop_block(self):
        blocks = windows_blocks()
        self.assertEqual(len(blocks), 3)
        doc = DOC.read_text(encoding="utf-8")
        shells = re.findall(r"```sh\n(.*?)```", doc, re.S)
        self.assertEqual(len(shells), 4)
        self.assertEqual(len(re.findall(r"```text\n", doc)), 1)
        for windows, posix in zip(blocks[:2], shells[:2], strict=True):
            self.assertEqual(re.findall(r"@'\n(.*?)\n'@", windows, re.S),
                             re.findall(r"<<'PY'\n(.*)\nPY\s*$", posix, re.S))
        for block in blocks:
            self.assertTrue(block.startswith("& {\ntry {\n"))
            self.assertTrue(block.endswith("}\n}\n"))
            self.assertIn("$ErrorActionPreference = 'Stop'", block)
            self.assertIn("$global:LASTEXITCODE = 2", block)
            self.assertIn("handoff_local_failure", block)
            self.assertNotRegex(block, r"(?im)^\s*exit\b")
            self.assertNotIn("Set-ExecutionPolicy", block)
            self.assertNotIn("Invoke-Expression", block)
            for forbidden in (">", "Out-File", "OutputEncoding", "PYTHONUTF8", "PYTHONIOENCODING"):
                self.assertNotIn(forbidden, block)
            for program in re.findall(r"@'\n(.*?)\n'@", block, re.S):
                program.encode("ascii")
        self.assertIn("UTF8Encoding ($false, $true)", blocks[2])


@unittest.skipUnless(sys.platform == "win32", "native Windows PowerShell 5.1 regression")
class WindowsHandoffStopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PS.is_file() or not PYTHON.is_file():
            raise unittest.SkipTest("verified Windows PowerShell / C:/Python312/python.exe absent")
        version = subprocess.run([str(PYTHON), "--version"], capture_output=True, check=True)
        if version.stdout.strip() != b"Python 3.12.6":
            raise unittest.SkipTest("requires verified Python 3.12.6")

    def setUp(self):
        evidence = os.environ.get("RD72_WINDOWS_HANDOFF_EVIDENCE")
        if evidence:
            Path(evidence).mkdir(parents=True, exist_ok=True)
            self.root = Path(mkdtemp(prefix=self._testMethodName + "-", dir=evidence))
        else:
            temporary = TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.root = Path(temporary.name)
        fixture = self.root / "synthetic study space"
        fixture.mkdir()
        self.study = create_study(fixture)
        self.before = inventory(self.study)
        self.blocks = windows_blocks()
        self.hooks = self.root / "audit hook"
        self.hooks.mkdir()
        (self.hooks / "sitecustomize.py").write_text(AUDIT, encoding="ascii")
        self.counter = 0
        self.request = self.cli("tools.qa.rd72_answer_request", "--study", self.study,
                                "--scenario-id", "s10-12")
        self.assertEqual(self.request.returncode, 0, self.request.stderr)
        self.answer = json.dumps(fill_request(json.loads(self.request.stdout)), separators=(",", ":"))

    def tearDown(self):
        self.assertEqual(inventory(self.study), self.before)

    def cli(self, module, *arguments):
        return subprocess.run([str(PYTHON), "-B", "-m", module, *map(str, arguments)],
                              cwd=ROOT, capture_output=True)

    def paste(self, index, out, *, answer=None, study=None, setup="", **updates):
        self.counter += 1
        stem = self.root / f"paste-{self.counter:02d}"
        env = os.environ.copy()
        env.pop("NOTE_TEXT", None)
        env.update(STUDY_DIR=str(study or self.study), SCENARIO_ID="s10-12", OUT_DIR=str(out),
                   ANSWER_TEXT=self.answer if answer is None else answer,
                   PYTHONPATH=str(self.hooks) + os.pathsep + str(ROOT),
                   PYTHONDONTWRITEBYTECODE="1", RD72_WINDOWS_AUDIT=str(stem.with_suffix(".audit.jsonl")))
        env.update(updates)
        # -Command - reads separate interactive input statements, not one -Command string.
        # The published block is unchanged; the following statement only records state.
        script = '''$beforeError = $ErrorActionPreference
$beforePipe = $OutputEncoding
$beforeConsole = [Console]::OutputEncoding
$beforeIO = $env:PYTHONIOENCODING
$beforeUTF8 = $env:PYTHONUTF8
''' + setup + "\n" + self.blocks[index] + '''

$handoffExit = $LASTEXITCODE
$state = @{ code = $handoffExit; errorRestored = ($beforeError -eq $ErrorActionPreference); pipeRestored = ($beforePipe -eq $OutputEncoding); consoleRestored = ($beforeConsole -eq [Console]::OutputEncoding); ioRestored = ($beforeIO -eq $env:PYTHONIOENCODING); utf8Restored = ($beforeUTF8 -eq $env:PYTHONUTF8); ps = $PSVersionTable.PSVersion.ToString() }
[Console]::Error.WriteLine('RD72_STATE=' + ($state | ConvertTo-Json -Compress))
exit $handoffExit
'''
        stem.with_suffix(".input.txt").write_text(script, encoding="ascii")
        argv = [str(PS), "-NoLogo", "-NoProfile", "-Command", "-"]
        result = subprocess.run(argv, cwd=ROOT, input=script.encode("ascii"), env=env, capture_output=True,
                                timeout=40)
        stem.with_suffix(".stdout").write_bytes(result.stdout)
        stem.with_suffix(".stderr").write_bytes(result.stderr)
        state_lines = re.findall(rb"RD72_STATE=([^\r\n]+)", result.stderr)
        self.assertEqual(len(state_lines), 1, result.stderr)
        state = json.loads(state_lines[0])
        self.assertTrue(state["ps"].startswith("5.1."), state)
        self.assertTrue(all(state[k] for k in ("errorRestored", "pipeRestored", "consoleRestored",
                                             "ioRestored", "utf8Restored")), state)
        self.assertEqual(state["code"], result.returncode)
        audit = stem.with_suffix(".audit.jsonl")
        calls = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()] if audit.exists() else []
        reviews = [call for call in calls if "tools.qa.rd72_answer_review" in call]
        record = {"argv": argv, "mode": "interactive stdin pipeline, not console paste or ps1",
                  "block_index": index, "block_sha256": hashlib.sha256(self.blocks[index].encode()).hexdigest(),
                  "exit": result.returncode, "state": state, "subprocess_calls": calls,
                  "review_calls": len(reviews), "study": str(self.study), "out": str(out)}
        stem.with_suffix(".command.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        stderr = re.sub(rb"RD72_STATE=[^\r\n]+\r?\n", b"", result.stderr)
        return subprocess.CompletedProcess(argv, result.returncode, result.stdout, stderr), reviews

    def assert_local_stop(self, result, reviews):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(reviews, [], "local failure must not launch the real review")
        self.assertNotIn(b'"status":"supported"', result.stdout)
        self.assertEqual(result.stdout, b"")

    def test_clean_request_save_and_real_review_bytes(self):
        out = self.root / "clean out space"
        result, reviews = self.paste(0, out)
        self.assertEqual((result.returncode, result.stdout, result.stderr, reviews), (0, b"", b"", []))
        self.assertEqual((out / "request.json").read_bytes(), self.request.stdout)
        result, reviews = self.paste(1, out)
        self.assertEqual((result.returncode, result.stdout, result.stderr, reviews), (0, b"", b"", []))
        note = '中文说明，只作数据 $(whoami) ; "quote"'
        result, reviews = self.paste(2, out, NOTE_TEXT=note)
        self.assertEqual(len(reviews), 1)
        self.assertEqual((out / "answer.json").read_bytes(), self.answer.encode("utf-8"))
        self.assertEqual((out / "note.txt").read_bytes(), note.encode("utf-8"))
        direct = self.cli("tools.qa.rd72_answer_review", "--study", self.study, "--scenario-id", "s10-12",
                          "--answer", out / "answer.json")
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (direct.returncode, direct.stdout, direct.stderr))
        self.assertEqual(json.loads(result.stdout)["status"], "supported")

    def test_existing_files_and_nested_paths_never_reach_review(self):
        old = self.root / "old supported"
        old.mkdir()
        (old / "answer.json").write_text(self.answer, encoding="utf-8")
        direct = self.cli("tools.qa.rd72_answer_review", "--study", self.study, "--scenario-id", "s10-12",
                          "--answer", old / "answer.json")
        self.assertEqual(direct.returncode, 0)
        kept = inventory(old)
        result, calls = self.paste(2, old, answer='{"schema":"replaced"}')
        self.assert_local_stop(result, calls)
        self.assertEqual(inventory(old), kept)
        note = self.root / "existing note"
        note.mkdir()
        (note / "note.txt").write_bytes(b"old note")
        result, calls = self.paste(2, note)
        self.assert_local_stop(result, calls)
        self.assertEqual(inventory(note), {"note.txt": hashlib.sha256(b"old note").hexdigest()})
        for out in (self.study, self.study / "nested out", self.study.parent,
                    self.root / "missing", self.root / "missing parent" / "out"):
            with self.subTest(out=out):
                result, calls = self.paste(2, out)
                self.assert_local_stop(result, calls)

    def test_encoding_write_and_precheck_failures_stop(self):
        for index, answer in enumerate(("", "[]", " \n{}", "\ufeff{}")):
            out = self.root / f"invalid text {index}"
            out.mkdir()
            result, calls = self.paste(2, out, answer=answer)
            self.assert_local_stop(result, calls)
            self.assertFalse((out / "answer.json").exists())
        for name, setup in (("surrogate", "$env:ANSWER_TEXT = '{' + [char]0xD800"),
                            ("write failure", "function New-Object { param($TypeName, $ArgumentList) "
                             "if ($TypeName -eq 'System.IO.FileStream') { throw 'injected FileStream failure' }; "
                             "Microsoft.PowerShell.Utility\\New-Object -TypeName $TypeName -ArgumentList $ArgumentList }")):
            out = self.root / name
            out.mkdir()
            result, calls = self.paste(2, out, setup=setup)
            self.assert_local_stop(result, calls)
            self.assertFalse((out / "answer.json").exists())
        out = self.root / "invalid arguments"
        out.mkdir()
        result, calls = self.paste(2, out, setup="Remove-Item Env:STUDY_DIR")
        self.assert_local_stop(result, calls)
        self.assertIn(b"precheck_exit=1", result.stderr)

        out = self.root / "note encoding failure"
        out.mkdir()
        result, calls = self.paste(2, out, setup="$env:NOTE_TEXT = [string][char]0xD800")
        self.assert_local_stop(result, calls)
        self.assertEqual((out / "answer.json").read_bytes(), self.answer.encode("utf-8"))
        self.assertFalse((out / "note.txt").exists())

    def test_create_new_races_stop_before_review_and_keep_partial_files(self):
        for filename in ("answer.json", "note.txt"):
            out = self.root / ("race " + filename)
            out.mkdir()
            # Another writer wins after the Python precheck but before CreateNew.
            setup = ("function Test-Path { param($LiteralPath) "
                     f"if ($LiteralPath.EndsWith('{filename}')) {{ "
                     "[System.IO.File]::WriteAllText($LiteralPath, 'race-winner'); return $false }; "
                     "Microsoft.PowerShell.Management\\Test-Path -LiteralPath $LiteralPath }")
            result, calls = self.paste(2, out, setup=setup, NOTE_TEXT="a note")
            self.assert_local_stop(result, calls)
            self.assertEqual((out / filename).read_bytes(), b"race-winner")
            if filename == "note.txt":
                self.assertEqual((out / "answer.json").read_bytes(), self.answer.encode("utf-8"))

    def test_real_content_mismatch_and_rejection_keep_exit_and_streams(self):
        wrong = deepcopy(json.loads(self.answer))
        wrong["assertions"][0]["value"] += 1
        cases = ((json.dumps(wrong), 1, "content_mismatch"), ("{invalid", 2, "rejected"),
                 ('{"schema":"rd72-answer-abstain-1","status":"abstain"}', 2, "rejected"))
        for index, (answer, code, status) in enumerate(cases):
            with self.subTest(status=status, answer=answer):
                out = self.root / f"review case {index}"
                out.mkdir()
                result, calls = self.paste(2, out, answer=answer)
                self.assertEqual(len(calls), 1)
                direct = self.cli("tools.qa.rd72_answer_review", "--study", self.study,
                                  "--scenario-id", "s10-12", "--answer", out / "answer.json")
                self.assertEqual(direct.returncode, code)
                self.assertEqual(json.loads(direct.stdout or direct.stderr)["status"], status)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (direct.returncode, direct.stdout, direct.stderr))

    def test_extract_refusals_keep_old_bytes_and_cli_diagnostics(self):
        old = self.root / "existing request"
        old.mkdir()
        (old / "request.json").write_bytes(b"keep")
        for out in (old, self.study / "inside", self.study.parent, self.root / "no parent" / "out"):
            result, calls = self.paste(0, out)
            self.assert_local_stop(result, calls)
        self.assertEqual((old / "request.json").read_bytes(), b"keep")
        out = self.root / "missing study request"
        result, calls = self.paste(0, out, study=self.root / "absent study")
        self.assert_local_stop(result, calls)
        self.assertFalse((out / "request.json").exists())
        self.assertEqual((out / "request.stdout").read_bytes(), b"")
        self.assertEqual(json.loads((out / "request.stderr").read_bytes())["error"]["classification"],
                         "invalid_evidence")


if __name__ == "__main__":
    unittest.main()
