from copy import deepcopy
from html import escape
import math
from pathlib import Path
import re
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from tests.design_study.test_report_support import ParsedReport
from tests.design_study.test_road_load_report import sample
from tools.design_study.errors import StudyError
from tools.design_study.report_style import ROAD_LOAD_STYLE, STYLE
from tools.design_study.road_load_report import render_road_load


def figure(summary):
    return render_road_load(summary).split('<figure class="decision-chart"', 1)[1].split('</figure>', 1)[0]


def plots(chart):
    return [ET.fromstring(svg) for svg in re.findall(r'<svg\b.*?</svg>', chart)]


def savings(summary, index, light, drag, preferred):
    scenario = summary['comparisons'][index]['scenario_id']
    summary['comparisons'][index]['preferred'] = preferred
    for entry in summary['savings']:
        if entry['scenario_id'] == scenario:
            entry['saving_W'] = light if entry['candidate_id'] == 'lighter' else drag


class DecisionChartTests(unittest.TestCase):
    def test_shared_symmetric_linear_scale_and_zero_alignment(self):
        data = sample()
        for i, values in enumerate(((10, 14, 'lower_drag'), (14, 10, 'lighter'),
                                    (0, 40, 'lower_drag'), (10, 10, 'tie'))):
            savings(data, i, *values)
        chart = figure(data)
        bars = [plot.find('rect') for plot in plots(chart)]
        self.assertEqual([float(bar.attrib['width']) for bar in bars], [50, 50, 500, 0])
        self.assertEqual([float(bar.attrib['x']) for bar in bars], [500, 450, 500, 500])
        for plot in plots(chart):
            self.assertEqual(plot.attrib['viewBox'], '0 0 1000 24')
            self.assertEqual(plot.find('line').attrib, {'x1': '500', 'x2': '500', 'y1': '0', 'y2': '24'})
        for value in ('−40 W', '+40 W', '0 W', '+4 W · 偏向减风阻', '-4 W · 偏向减重'):
            self.assertIn(value, chart)

    def test_tiny_difference_has_no_minimum_bar_or_false_zero_text(self):
        data = sample()
        tiny = math.nextafter(12.0, math.inf) - 12.0
        savings(data, 0, 12.0, 12.0 + tiny, 'lower_drag')
        chart = figure(data)
        bar = plots(chart)[0].find('rect')
        self.assertGreater(float(bar.attrib['width']), 0)
        self.assertLess(float(bar.attrib['width']), 1e-10)
        self.assertIn(f'{tiny:+.9g} W · 偏向减风阻', chart)
        self.assertNotIn('+0 W', chart)

    def test_exact_ties_have_zero_width_and_no_winner(self):
        data = sample()
        for i in range(4):
            savings(data, i, 10, 10, 'tie')
        chart = figure(data)
        self.assertEqual(chart.count('0 W · 平局'), 4)
        self.assertNotIn(' W · 偏向', chart)
        self.assertTrue(all(float(plot.find('rect').attrib['width']) == 0 for plot in plots(chart)))
        self.assertNotIn('+0 W', chart)
        self.assertNotIn('−0 W', chart)

    def test_smallest_positive_float_is_not_printed_as_zero(self):
        data = sample()
        for i in range(4):
            savings(data, i, 0.0, 5e-324, 'lower_drag')
        chart = figure(data)
        self.assertIn('+4.94065646e-324 W', chart)
        self.assertTrue(all(float(plot.find('rect').attrib['width']) == 500 for plot in plots(chart)))

    def test_large_finite_extent_does_not_overflow_geometry(self):
        data = sample()
        savings(data, 0, 0, 1e308, 'lower_drag')
        savings(data, 1, 1e308, 0, 'lighter')
        bars = [plot.find('rect') for plot in plots(figure(data))]
        self.assertEqual([float(bar.attrib['width']) for bar in bars[:2]], [500, 500])
        self.assertEqual([float(bar.attrib['x']) for bar in bars[:2]], [500, 0])

    def test_overflowing_difference_is_unavailable_not_a_winner(self):
        data = sample()
        savings(data, 0, -1e308, 1e308, 'lower_drag')
        chart = figure(data)
        self.assertIsNone(plots(chart)[0].find('rect'))
        self.assertIn('差值不可用', chart)
        self.assertNotIn('+inf W', chart)

    def test_missing_partial_invalid_and_unknown_never_draw_a_winner(self):
        for defect in ('case', 'pair', 'base', 'partial', 'unknown', 'failed', 'nan', 'inf', 'bool'):
            with self.subTest(defect=defect):
                data = sample()
                if defect == 'case':
                    data['cases'].pop(1)
                elif defect == 'pair':
                    data['savings'].pop(0)
                elif defect == 'base':
                    data['savings'][0]['baseline_case_id'] = 'other'
                elif defect == 'partial':
                    data['cases'][1]['record_status'] = 'partial'
                elif defect == 'unknown':
                    data['comparisons'][0]['preferred'] = 'unknown'
                elif defect == 'failed':
                    data['execution_status'] = 'failed'
                else:
                    data['savings'][0]['saving_W'] = {'nan': math.nan, 'inf': math.inf, 'bool': True}[defect]
                chart = figure(data)
                self.assertIsNone(plots(chart)[0].find('rect'))
                self.assertIn('差值不可用', chart)

    def test_no_comparable_rows_have_no_fabricated_scale_or_winner(self):
        data = sample()
        data['execution_status'] = 'failed'
        chart = figure(data)
        self.assertNotIn('<rect', chart)
        self.assertNotIn(' W · 偏向', chart)
        self.assertNotIn(' W · 平局', chart)
        self.assertNotIn('+', chart)
        data.update(cases=[], savings=[], comparisons=[])
        chart = figure(data)
        self.assertIn('暂无可比较的工况', chart)
        self.assertEqual(plots(chart), [])

    def test_stable_speed_coefficient_and_scenario_order_including_missing_coordinates(self):
        data = sample()
        data['comparisons'][2]['initial_speed_mps'] = None
        data['comparisons'][3]['rolling_coefficient'] = None
        expected = figure(data)
        self.assertLess(expected.index('high_b'), expected.index('high_a'))
        self.assertIn('缺失 km/h', expected)
        self.assertIn('滚阻系数 缺失', expected)
        for key in ('comparisons', 'cases', 'savings'):
            data[key].reverse()
        self.assertEqual(figure(data), expected)

    def test_chart_text_is_escaped_and_chart_is_static_and_accessible(self):
        data = sample()
        attack = '<script>" & <img src="https://example.invalid" onerror="x">'
        data['comparisons'][0]['scenario_id'] = attack
        for entry in data['cases'] + data['savings']:
            if entry['scenario_id'] == 'low_a':
                entry['scenario_id'] = attack
        chart = figure(data)
        self.assertIn(escape(attack, quote=True), chart)
        self.assertNotIn(attack, chart)
        page = render_road_load(data)
        parsed = ParsedReport(page.encode())
        self.assertIn('decision-title', parsed.attributes('figure', 'aria-labelledby'))
        self.assertIn('decision-note', parsed.attributes('figure', 'aria-describedby'))
        self.assertEqual(parsed.attributes('svg', 'aria-hidden'), ('true',) * 4)
        self.assertEqual(parsed.attributes('svg', 'focusable'), ('false',) * 4)
        self.assertFalse({'script', 'img', 'link', 'iframe', 'object', 'form'} & {tag for tag, _ in parsed.elements})
        self.assertIn("default-src 'none'", page)
        self.assertTrue(all(href.startswith('#evidence-') for href in parsed.attributes('a', 'href')))
        for phrase in ('负值向左偏向减重', '正值向右偏向减风阻', '0 为平局', '线性比例', '模型初始行'):
            self.assertIn(phrase, chart)

    def test_chart_precedes_unchanged_table_evidence_and_states(self):
        data = sample()
        before = deepcopy(data)
        with patch('pathlib.Path.open', side_effect=AssertionError('filesystem access')):
            page = render_road_load(data)
        self.assertEqual(data, before)
        self.assertLess(page.index('<figure'), page.index('<table'))
        parsed = ParsedReport(page.encode())
        self.assertEqual(len(parsed.attributes('data', 'value')), 12)
        self.assertEqual(len(parsed.attributes('details', 'open')), 0)
        self.assertEqual(parsed.attributes('strong', 'class'), ('lower_drag', 'lighter', 'tie', 'lighter'))
        self.assertIn('unvalidated', page)
        self.assertIn('not_checked', page)
        self.assertEqual(len(parsed.attributes('a', 'href')), 4)

    def test_narrow_print_and_common_styles_stay_separate(self):
        self.assertNotIn('decision-chart', STYLE)
        self.assertIn('@media screen and (max-width: 50rem)', ROAD_LOAD_STYLE)
        self.assertIn('.decision-plot { grid-column: 1 / -1; grid-row: 2 }', ROAD_LOAD_STYLE)
        self.assertIn('.decision-chart { break-inside: avoid }', ROAD_LOAD_STYLE)
        self.assertIn('.decision-plot rect { fill: #000 }', ROAD_LOAD_STYLE)
        self.assertNotIn('min-width', ROAD_LOAD_STYLE.split('.decision-plot {', 1)[1].split('}', 1)[0])
        self.assertNotIn('url(', ROAD_LOAD_STYLE)

    def test_output_size_guard_still_includes_chart(self):
        with patch('tools.design_study.road_load_report.MAX_METADATA_BYTES', 100):
            with self.assertRaisesRegex(StudyError, 'exceeds bounded metadata'):
                render_road_load(sample())

    def test_implementation_files_stay_within_effective_line_limit(self):
        root = Path(__file__).resolve().parents[2]
        for name in ('road_load_report.py', 'report_style.py'):
            lines = (root / 'tools' / 'design_study' / name).read_text(encoding='utf-8').splitlines()
            self.assertLessEqual(sum(bool(line.strip()) and not line.lstrip().startswith('#') for line in lines), 250)
