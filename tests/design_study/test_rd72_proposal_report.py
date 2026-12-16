"""Subprocess coverage for offline proposal HTML and unchanged JSON output."""

from __future__ import annotations

import copy
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from tools.qa.rd72_proposal import load_pilot, main, make_plan, propose
from tools.qa.rd72_proposal_report import render_html

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
BASE = ["--input", str(PILOT)]
SPECS = (("--mass-kg", "1540", "60 kg", "10 kg", "再减少"),
         ("--drag-area-m2", "0.61", "0.04 m²", "0.01 m²", "再减少"),
         ("--mass-kg", "1599", "1 kg", "49 kg", "回调增加"),
         ("--drag-area-m2", "0.64", "0.01 m²", "0.02 m²", "回调增加"))


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.stack, self.tags, self.text, self.ids, self.links = [], [], [], [], []
        self.feed(text)
        self.close()
        if self.stack:
            raise AssertionError(self.stack)

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        self.tags.append((tag, attrs))
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.links.append(attrs["href"])
        if tag not in {"meta", "br"}:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise AssertionError(tag)

    def handle_data(self, text):
        self.text.append(text)


class ProposalReportTests(unittest.TestCase):
    def setUp(self):
        self.original = PILOT.read_bytes()

    def tearDown(self):
        self.assertEqual(PILOT.read_bytes(), self.original)

    def invoke(self, args, encoding=None):
        env = os.environ.copy()
        env.pop("PYTHONUTF8", None)
        env.pop("PYTHONIOENCODING", None)
        if encoding:
            env["PYTHONIOENCODING"] = encoding
        return subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_proposal", *args],
                              cwd=ROOT, env=env, capture_output=True, timeout=30, check=False)

    def html(self, flag, token, encoding=None):
        result = self.invoke([*BASE, flag, token, "--format", "html"], encoding)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertFalse(result.stdout.startswith(b"\xef\xbb\xbf"))
        return result.stdout.decode("utf-8")

    def test_four_targets_and_complete_per_case_evidence(self):
        for flag, token, base_delta, prior_delta, direction in SPECS:
            with self.subTest(target=token):
                page = self.html(flag, token)
                doc = Document(page)
                text = "".join(doc.text)
                payload = json.loads(self.invoke([*BASE, flag, token]).stdout)
                for expected in (base_delta, prior_delta, direction, "原基准", "原候选", "拟议绝对目标",
                                 "只读提案", "不会写回 pilot", "未授权", "结果未知", "assumed", "unvalidated",
                                 "预计记录行数", "预计运行次数", "预计重放次数", "已启动", "历史剩余"):
                    self.assertIn(expected, text)
                self.assertEqual(len([tag for tag, _ in doc.tags if tag == "article"]), 4)
                for row in payload["affected_cases"]:
                    for key in ("scenario_id", "candidate_id", "option", "before_case_id", "after_case_id"):
                        self.assertIn(str(row[key]), text)
                self.assertIn(payload["study_identity"], text)
                self.assertIn(payload["original"]["source_sha256"], text)
                if direction == "回调增加":
                    self.assertIn("目标比原候选更接近基准", text)

    def test_legal_adjacent_numbers_never_look_equal(self):
        for flag, token, delta, direction in (
            ("--mass-kg", "1549.9999999999998", "0.0000000000002 kg", "再减少"),
            ("--mass-kg", "1550.0000000000002", "0.0000000000002 kg", "回调增加"),
            ("--drag-area-m2", "0.6199999999999999", "0.0000000000000001 m²", "再减少"),
            ("--drag-area-m2", "0.6200000000000001", "0.0000000000000001 m²", "回调增加")):
            with self.subTest(token=token):
                page = self.html(flag, token)
                self.assertIn(token, page)
                self.assertIn(direction, page)
                self.assertIn(delta, "".join(Document(page).text))

    def test_default_and_explicit_json_are_byte_identical(self):
        for flag, token, *_ in SPECS:
            default = self.invoke([*BASE, flag, token])
            explicit = self.invoke([*BASE, flag, token, "--format=json"])
            self.assertEqual(default.returncode, 0)
            self.assertEqual((explicit.stdout, explicit.stderr, explicit.returncode),
                             (default.stdout, default.stderr, default.returncode))
            self.assertTrue(default.stdout.isascii())

    def test_default_gbk_ascii_pipes_preserve_utf8_bytes(self):
        expected = self.html("--mass-kg", "1540")
        for encoding in ("gbk", "ascii", "utf-8"):
            self.assertEqual(self.html("--mass-kg", "1540", encoding), expected)

    def test_invalid_inputs_have_only_existing_json_stderr(self):
        tests = [[*BASE, "--mass-kg", "1540", "--format", "xml"],
                 [*BASE, "--mass-kg", "1540", "--format", "html", "--format=html"],
                 [*BASE, "--mass-kg", "1540", "--format=json", "--format", "html"],
                 [*BASE, "--input", str(PILOT), "--mass-kg", "1540"],
                 [*BASE, "--mass-kg", "1540", "--mass-kg=1540"],
                 [*BASE, "--drag-area-m2", "0.61", "--drag-area-m2=0.61"],
                 [*BASE, "--mass-kg", "1540", "--drag-area-m2", "0.61"],
                 [*BASE], ["--mass-kg", "1540"],
                 [*BASE, "--proposal", "secret.json", "--mass-kg", "1540"]]
        tests += [[*BASE, "--mass-kg", token] for token in
                  ("1550", "1600", "999", "NaN", "1e3", "1540 kg", "1540.000000000000000001")]
        for args in tests:
            if "--format" not in args and not any(a.startswith("--format=") for a in args):
                args += ["--format", "html"]
            with self.subTest(args=args):
                result = self.invoke(args, "ascii")
                self.assertEqual((result.returncode, result.stdout), (2, b""))
                self.assertTrue(result.stderr.isascii())
                payload = json.loads(result.stderr)
                self.assertEqual(payload["command_status"], "failed")
                self.assertEqual(payload["scientific_validation"], "unvalidated")
                self.assertNotIn(str(ROOT).encode(), result.stderr)
        with patch("tools.qa.rd72_proposal.load_pilot", side_effect=AssertionError("opened")):
            with patch("sys.stderr"):
                self.assertEqual(main(["--input", "absent", "--mass-kg", "1540",
                                       "--format", "html", "--format=html"]), 2)

    def test_host_information_is_absent_and_wrong_bytes_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="rd72-private-") as tmp:
            source = Path(tmp) / "private-name.json"
            source.write_bytes(self.original)
            result = self.invoke(["--input", str(source), "--mass-kg", "1540", "--format", "html"])
            self.assertEqual(result.returncode, 0)
            for secret in (str(ROOT), tmp, source.name, "pilot.json", "reference", "overrides"):
                self.assertNotIn(secret, result.stdout.decode("utf-8"))
            source.write_bytes(self.original + b"\n")
            result = self.invoke(["--input", str(source), "--mass-kg", "1540", "--format", "html"])
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertNotIn(tmp.encode(), result.stderr)

    def test_semantic_structure_offline_resources_focus_and_print(self):
        page = self.html("--mass-kg", "1540")
        doc = Document(page)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        for link in doc.links:
            self.assertTrue(link.startswith("#"))
            self.assertIn(link[1:], doc.ids)
        self.assertEqual(sum(tag == "h1" for tag, _ in doc.tags), 1)
        self.assertEqual(sum(tag == "main" for tag, _ in doc.tags), 1)
        for tag, attrs in doc.tags:
            self.assertNotIn(tag, {"script", "iframe", "object", "embed", "form", "input", "img", "link"})
            self.assertNotIn("src", attrs)
            self.assertFalse(any(key.startswith("on") for key in attrs))
        for required in ("overflow-wrap:anywhere", "minmax(0,1fr)", "@media (max-width:40rem)",
                         "@media print", ":focus-visible", "details::details-content", "content-visibility:visible",
                         "display:inline-block; max-width:100%", "default-src 'none'"):
            self.assertIn(required, page)
        self.assertNotRegex(page, r"(?i)https?://|@import|url\s*\(")

    def test_renderer_uses_snapshot_without_mutation_or_io_and_escapes_text(self):
        payload = propose(PILOT, mass_kg="1540")
        original = copy.deepcopy(payload)
        payload["affected_cases"][0]["scenario_id"] = '<script>alert("x")</script>'
        with patch("builtins.open", side_effect=AssertionError("read")), \
             patch("tools.qa.rd72_proposal.make_plan", side_effect=AssertionError("plan")):
            page = render_html(payload)
        self.assertNotIn('<script>alert', page)
        self.assertIn("&lt;script&gt;", page)
        payload["affected_cases"][0]["scenario_id"] = original["affected_cases"][0]["scenario_id"]
        self.assertEqual(payload, original)

    def test_html_has_one_input_snapshot_and_only_original_two_plans(self):
        buffer = io.BytesIO()
        with io.TextIOWrapper(buffer, encoding="ascii", write_through=True) as stdout:
            with patch("tools.qa.rd72_proposal.load_pilot", wraps=load_pilot) as load, \
                 patch("tools.qa.rd72_proposal.make_plan", wraps=make_plan) as plan, \
                 contextlib.redirect_stdout(stdout):
                self.assertEqual(main([*BASE, "--mass-kg", "1540", "--format", "html"]), 0)
            self.assertEqual(load.call_count, 1)
            self.assertEqual(plan.call_count, 2)
            self.assertIn("只读提案", buffer.getvalue().decode("utf-8"))

    def test_cli_and_report_line_budgets(self):
        for name in ("rd72_proposal.py", "rd72_proposal_report.py"):
            lines = (ROOT / "tools/qa" / name).read_text(encoding="utf-8").splitlines()
            count = sum(bool(line.strip()) and not line.lstrip().startswith("#") for line in lines)
            self.assertLessEqual(count, 250, name)

    def test_documented_save_keeps_raw_bytes_and_refuses_overwrite_or_failure(self):
        doc = (ROOT / "tools/qa/rd72/PROPOSAL.md").read_text(encoding="utf-8")
        script = re.search(r"\$saveProposal = @'\n(.*?)\n'@", doc, re.S).group(1)
        self.assertTrue(script.isascii())
        with tempfile.TemporaryDirectory(prefix="rd72-save-") as tmp:
            target = Path(tmp) / "review.html"
            def save(token="1540"):
                return subprocess.run([sys.executable, "-B", "-", str(target), *BASE,
                                       "--mass-kg", token, "--format", "html"],
                                      input=script.encode("ascii"), cwd=ROOT, capture_output=True, timeout=30)
            good = save()
            self.assertEqual((good.returncode, good.stderr), (0, b""))
            saved = target.read_bytes()
            self.assertEqual(saved.decode("utf-8"), self.html("--mass-kg", "1540"))
            self.assertNotEqual(save().returncode, 0)
            self.assertEqual(target.read_bytes(), saved)
            target = Path(tmp) / "failed.html"
            bad = save("NaN")
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(bad.stdout, b"")
            self.assertEqual(json.loads(bad.stderr)["command_status"], "failed")
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
