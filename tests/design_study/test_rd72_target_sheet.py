"""Passive target-sheet view, using the real frozen pilot and exact upstream data."""

from __future__ import annotations

import copy
import hashlib
import inspect
import subprocess
import sys
import unittest
from decimal import ROUND_UP, localcontext
from fractions import Fraction
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import StudyError
from tools.qa import rd72_target_sheet as sheet
from tools.qa.rd72_all_case_targets import all_case_targets
from tools.qa.study_plan_input import INPUT_LIMIT

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.tags = []
        self.attrs = []
        self.rows = []
        self.row = None
        self.declarations = []
        self.feed(text)
        self.close()
        if self.stack:
            raise AssertionError(self.stack)

    def handle_decl(self, decl):
        self.declarations.append(decl)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append((tag, dict(attrs)))
        if tag not in {"meta", "br"}:
            self.stack.append(tag)
        if tag == "tr":
            self.row = []

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise AssertionError("unbalanced: " + tag)
        if tag == "tr":
            self.rows.append(" ".join(self.row))
            self.row = None

    def handle_data(self, data):
        if self.row is not None:
            self.row.append(data)


class TargetSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = PILOT.read_bytes()
        cls.result = all_case_targets(PILOT)
        cls.payload = sheet.render_target_sheet(PILOT)
        cls.html = cls.payload.decode("utf-8", errors="strict")

    def test_repeatable_complete_utf8_and_size(self):
        self.assertEqual(self.payload, sheet.render_target_sheet(str(PILOT)))
        with localcontext() as context:
            context.prec = 3
            context.rounding = ROUND_UP
            self.assertEqual(self.payload, sheet.render_target_sheet(PILOT))
        self.assertFalse(self.payload.startswith(b"\xef\xbb\xbf"))
        self.assertLessEqual(len(self.payload), sheet.MAX_HTML_BYTES)
        self.assertEqual(self.payload.decode("utf-8").encode("utf-8"), self.payload)
        self.assertTrue(self.html.startswith("<!doctype html>"))
        self.assertTrue(self.html.endswith("</body></html>"))
        document = Document(self.html)
        self.assertEqual(document.declarations, ["doctype html"])
        self.assertEqual(document.tags.count("main"), 1)
        self.assertEqual(document.tags.count("article"), 4)
        self.assertEqual(document.tags.count("table"), 4)
        self.assertIn(("html", {"lang": "zh-CN"}), document.attrs)

    def test_single_real_upstream_call_and_single_bounded_file_read(self):
        real_open = Path.open
        opened, reads = [], []

        class Probe:
            def __init__(self, stream):
                self.stream = stream

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.stream.close()

            def read(self, size):
                reads.append(size)
                return self.stream.read(size)

        def open_file(path, mode="r", *args, **kwargs):
            opened.append((path, mode))
            self.assertEqual(mode, "rb")
            return Probe(real_open(path, mode, *args, **kwargs))

        with patch.object(Path, "open", open_file), \
                patch.object(sheet, "all_case_targets", wraps=all_case_targets) as upstream:
            actual = sheet.render_target_sheet(PILOT)
        upstream.assert_called_once_with(PILOT)
        self.assertEqual(opened, [(PILOT, "rb")])
        self.assertEqual(reads, [INPUT_LIMIT + 1])
        self.assertEqual(actual, self.payload)
        self.assertEqual(PILOT.read_bytes(), self.raw)

    def test_each_real_row_conditions_powers_bound_margin_and_identity(self):
        evidence = [row for row in Document(self.html).rows if "精确：" in row]
        expected = [row for aperture in self.result["apertures"].values()
                    for design in aperture["designs"].values() for row in design["rows"]]
        self.assertEqual(len(evidence), 24)
        for actual, row in zip(evidence, expected):
            self.assertIn(row["scenario_id"], actual)
            for key in ("speed_m_s", "crr", "density_kg_m3", "plan_density_kg_m3",
                        "critical_absolute_target", "candidate_power_W", "opponent_power_W", "power_margin_W"):
                self.assertIn("精确： " + str(row[key]), actual)
            for case_id in row["plan_case_ids"].values():
                self.assertIn(case_id, actual)
            self.assertEqual("控制开界" in actual, row["controls_intersection"])

    def test_summary_is_derived_from_all_four_designs(self):
        for aperture in self.result["apertures"].values():
            for design in aperture["designs"].values():
                rendered = sheet._design(design, "检查")
                self.assertIn('<code>' + design["target_token"] + '</code>', rendered)
                unit = "kg" if design["parameter"] == "mass-kg" else "m²"
                for key in ("baseline", "previous_override", "reduction_from_baseline", "step",
                            "critical_absolute_target"):
                    self.assertIn(sheet._summary_quantity(design[key], unit), rendered)
                self.assertIn(sheet._summary_quantity(design["worst_power_margin_W"], "W"), rendered)
                less = design["one_grid_less"]
                self.assertIn('<code>' + less["target_token"] + '</code>', rendered)
                self.assertIn('<code>' + str(less["worst_margin_W"]) + '</code>', rendered)
                self.assertIn("合法性：合法；性能：未达", rendered)
                self.assertIn("相等也失败", rendered)
                self.assertIn(design["controlling_scenario_id"], rendered)
        self.assertLess(self.html.index("先看名义密度"), self.html.index("再看密度两端压力测试"))

    def test_identity_provenance_and_limits_are_visible(self):
        self.assertIn(hashlib.sha256(self.raw).hexdigest(), self.html)
        self.assertIn(self.result["canonical_identity"]["study_identity"], self.html)
        for text in ("assumed", "unknown", "unvalidated", "未校准研究原型", "不是实测不确定度",
                     "不能合并", "全域最优", "制造可行", "真实能耗", "已验证", "显示舍入不参与判决"):
            self.assertIn(text, self.html)
        self.assertNotIn(str(PILOT), self.html)
        self.assertNotIn(PILOT.as_posix(), self.html)

    def test_no_active_content_or_external_resources(self):
        document = Document(self.html)
        allowed = {"html", "head", "meta", "title", "style", "body", "main", "header", "p", "h1",
                   "h2", "h3", "section", "div", "article", "dl", "dt", "dd", "strong", "span", "small",
                   "code", "details", "summary", "table", "caption", "thead", "tbody", "tr", "th", "td", "br"}
        self.assertLessEqual(set(document.tags), allowed)
        for tag, attrs in document.attrs:
            for name in attrs:
                self.assertFalse(name.startswith("on"))
                self.assertNotIn(name, {"href", "src", "srcset", "action", "formaction", "http-equiv", "style"})
        for forbidden in ("url(", "@import", "javascript:", "http://", "https://", "file://"):
            self.assertNotIn(forbidden, self.html.lower())

    def test_small_values_and_display_ties_keep_exact_sign(self):
        positive, negative = Fraction(1, 10 ** 40), Fraction(-1, 10 ** 40)
        self.assertIn("1e-40", sheet._quantity(positive, "W"))
        self.assertIn("-1e-40", sheet._quantity(negative, "W"))
        self.assertIn(str(positive), sheet._quantity(positive))
        self.assertIn(str(negative), sheet._quantity(negative))
        self.assertEqual(sheet._sign(positive), "正（严格更低）")
        self.assertEqual(sheet._sign(negative), "负（未达）")
        self.assertIn("相等", sheet._sign(Fraction(0)))
        above, below = Fraction(1455) + positive, Fraction(1455) - positive
        self.assertNotEqual(sheet._quantity(above), sheet._quantity(below))

    def test_absent_target_is_distinct_from_zero_in_display_only(self):
        design = copy.deepcopy(next(iter(self.result["apertures"]["nominal_density"]["designs"].values())))
        for key in ("representable_target", "target_token", "reduction_from_baseline", "worst_margin",
                    "worst_power_margin_W", "one_grid_less"):
            design[key] = None
        for row in design["rows"]:
            for key in ("candidate_power_W", "opponent_power_W", "power_margin_W"):
                row[key] = None
        rendered = sheet._design(design, "仅测试显示分支")
        self.assertIn("无可表示目标", rendered)
        self.assertIn("不是零", rendered)
        self.assertIn("未提供余量", rendered)
        self.assertNotIn('class="target"', rendered)
        self.assertNotEqual(sheet._quantity(None), sheet._quantity(Fraction(0)))

    def test_syntax_and_performance_remain_separate_in_display_only(self):
        design = copy.deepcopy(next(iter(self.result["apertures"]["nominal_density"]["designs"].values())))
        design["one_grid_less"]["syntactic_exclusion"] = "equals the current override"
        design["one_grid_less"]["performance_not_met"] = True
        design["one_grid_less"]["equality_fails"] = True
        rendered = sheet._design(design, "仅测试显示分支")
        self.assertIn("合法性：拒绝：equals the current override；性能：未达", rendered)
        self.assertIn("相等失败证据：有", rendered)

    def test_foreign_text_is_escaped_in_display_only(self):
        result = copy.deepcopy(self.result)
        attack = '<script src="x">&\'测试</script>'
        result["canonical_identity"]["study_id"] = attack
        with patch.object(sheet, "all_case_targets", return_value=result):
            rendered = sheet.render_target_sheet(PILOT).decode("utf-8")
        self.assertIn("&lt;script src=&quot;x&quot;&gt;&amp;&#x27;测试&lt;/script&gt;", rendered)
        self.assertNotIn("<script", rendered)
        Document(rendered)

    def test_upstream_rejections_and_failure_propagate(self):
        for value in (True, {"study_identity": "unbound"}, b"{}", 1):
            with self.assertRaises(ValueError):
                sheet.render_target_sheet(value)
        for path in ("https://example.invalid/pilot.json", "//server/share/pilot.json"):
            with self.assertRaises(StudyError):
                sheet.render_target_sheet(path)
        error = OSError("read failed")
        with patch.object(sheet, "all_case_targets", side_effect=error) as upstream:
            with self.assertRaises(OSError) as caught:
                sheet.render_target_sheet(PILOT)
        self.assertIs(caught.exception, error)
        upstream.assert_called_once_with(PILOT)
        with patch.object(sheet, "MAX_HTML_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "128 KiB"):
                sheet.render_target_sheet(PILOT)

    def test_responsive_keyboard_print_and_high_contrast_contract(self):
        regions = [attrs for tag, attrs in Document(self.html).attrs if tag == "div" and attrs.get("role") == "region"]
        self.assertEqual(len(regions), 4)
        for region in regions:
            self.assertEqual(region["tabindex"], "0")
            self.assertIn("横向滚动", region["aria-label"])
        for token in ("width=device-width", "minmax(0,1fr)", "grid-template-columns: 1fr", "overflow-x: auto",
                      ":focus-visible", "@media print", "forced-colors: active", "overflow-wrap: anywhere"):
            self.assertIn(token, self.html)

    def test_source_only_stdlib_and_no_optional_install_dependency(self):
        completed = subprocess.run(
            [sys.executable, "-B", "-S", "-c",
             "from pathlib import Path; from tools.qa.rd72_target_sheet import render_target_sheet; "
             "data=render_target_sheet(Path('tools/qa/rd72/pilot.json')); print(len(data))"],
            cwd=ROOT, capture_output=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, b"")
        self.assertEqual(int(completed.stdout), len(self.payload))
        self.assertEqual(tuple(inspect.signature(sheet.render_target_sheet).parameters), ("path",))


if __name__ == "__main__":
    unittest.main()
