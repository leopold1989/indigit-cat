"""Self-contained HTML for a road_load_summary snapshot. No archive or solver access."""

from dataclasses import dataclass
import math

from .errors import ErrorCode, StudyError
from .record_io import MAX_METADATA_BYTES
from .report_primitives import Html, code, details, facts, join, text


_LABELS = {"baseline": "基准", "lighter": "减重", "lower_drag": "减风阻"}
_OUTCOMES = {"lighter": "减重", "lower_drag": "减风阻", "tie": "并列", "unknown": "证据不足"}


@dataclass(frozen=True)
class _Row:
    comparison: dict
    cases: dict
    savings: dict
    execution_status: str

    def saving(self, name):
        entry = self.savings.get(name)
        if (self.execution_status == "completed" and _available(entry, "saving_W")
                and _available(self.cases.get(name), "power_W")
                and _available(self.cases.get("baseline"), "power_W")):
            return entry["saving_W"]
        return None

    @property
    def preferred(self):
        choice = self.comparison["preferred"]
        if choice not in _OUTCOMES or self.saving("lighter") is None or self.saving("lower_drag") is None:
            return "unknown"
        return choice


def _number(value):
    return value if type(value) in (float, int) and math.isfinite(value) else None


def _index(records, *fields):
    indexed = {}
    for record in records:
        key = tuple(record[field] for field in fields)
        if key in indexed:
            raise StudyError(ErrorCode.DUPLICATE, "road-load." + fields[0], "duplicate report identity")
        indexed[key] = record
    return indexed


def _rows(summary):
    cases = _index(summary["cases"], "case_id")
    savings = _index(summary["savings"], "scenario_id", "candidate_id")
    comparisons = _index(summary["comparisons"], "scenario_id")
    rows = []
    for (scenario,), comparison in comparisons.items():
        matched, paired = {}, {}
        for name in _LABELS:
            case_id = comparison[name + "_case_id"]
            case = cases.get((case_id,))
            if case and case_id and (case["scenario_id"], case["candidate_id"]) == (scenario, name):
                matched[name] = case
            if name == "baseline":
                continue
            saving = savings.get((scenario, name))
            if (saving and saving["case_id"] == case_id
                    and saving["baseline_case_id"] == comparison["baseline_case_id"]):
                paired[name] = saving
        rows.append(_Row(comparison, matched, paired, summary["execution_status"]))
    return sorted(rows, key=lambda row: (
        row.comparison["initial_speed_mps"] is None, row.comparison["initial_speed_mps"],
        row.comparison["rolling_coefficient"] is None, row.comparison["rolling_coefficient"],
        row.comparison["scenario_id"],
    ))


def _available(item, field):
    return (item is not None and item["status"] == "available" and _number(item[field]) is not None
            and ("record_status" not in item or item["record_status"] == "complete"))


def _speed(value):
    value = _number(value)
    return f"{value * 3.6:.8g}" if value is not None else "缺失"


def _coefficient(value):
    value = _number(value)
    return f"{value:.3f}" if value is not None and round(value, 3) == value else text(value).value


def _findings(rows, findings) -> str:
    if not findings:
        reason = "旧摘要缺少控制变量证据，无法判断滚阻系数对排序的影响。" if rows else "暂无可比较的工况。"
        return f'<p class="finding" data-status="insufficient_evidence">{reason}</p>'
    indexed = {row.comparison["scenario_id"]: i for i, row in enumerate(rows)}
    statements = []
    for finding in findings:
        status, speed = text(finding["status"]).value, _speed(finding["initial_speed_mps"])
        links = []
        for point in finding["points"]:
            name = point["scenario_id"]
            coefficient = _coefficient(point["rolling_coefficient"])
            links.append(f'<a href="#evidence-{indexed[name]}">{text(name).value}（{coefficient} · {_OUTCOMES[point["preferred"]]}）</a>')
        context = " · ".join(filter(None, (finding["comparison_group_id"], ", ".join(finding["differing_inputs"]))))
        hint = "建议优先补测滚阻系数。" if finding["recommended_parameter"] == "rolling-coefficient" else ""
        statements.append(f'<p class="finding" data-status="{status}">{speed} km/h　{text(finding["reason"]).value}{hint} '
                          f'{"；".join(links)} <small>{text(context).value}</small></p>')
    return "".join(statements)


def _power_cell(value, precision=9):
    return "缺失" if value is None else f'<data value="{value}">{value:.{precision}g}</data>'


def _summary_row(row, index):
    light, drag, choice = row.saving("lighter"), row.saving("lower_drag"), row.preferred
    gap = None if choice == "unknown" else abs(light - drag)
    scenario = text(row.comparison["scenario_id"]).value
    return (
        f'<tr><th scope="row" data-label="初速 / km/h">{_speed(row.comparison["initial_speed_mps"])}</th>'
        f'<td data-label="滚阻系数">{_coefficient(row.comparison["rolling_coefficient"])}</td>'
        f'<td data-label="减重 / W">{_power_cell(light)}</td>'
        f'<td data-label="减风阻 / W">{_power_cell(drag)}</td>'
        f'<td data-label="领先量 / W">{_power_cell(gap, 6)}</td>'
        f'<td data-label="节省更多"><strong class="{choice}">{_OUTCOMES[choice]}</strong></td>'
        f'<td data-label="工况证据"><a href="#evidence-{index}">{scenario}</a></td></tr>'
    )


def _case_section(row, name):
    case = row.cases.get(name)
    heading = f'<h3>{_LABELS[name]}</h3>'
    if not case:
        return Html(heading + '<p>缺少匹配案例</p>' + code(row.comparison[name + "_case_id"]).value)
    values = [("案例 ID", code(case["case_id"]))]
    if "record_status" in case:
        values.append(("记录状态", text(case["record_status"])))
    values.extend((
        ("读数状态", text(case["status"])),
        ("数据行（从 0 起）", text(case["row_index"])),
        ("初速 / m/s", text(case["speed_mps"])),
        ("滚动阻力 / N", text(case["rolling_x_N"])),
        ("空气阻力 / N", text(case["aero_x_N"])),
        ("初始阻力功率 / W", text(case["power_W"])),
    ))
    if name != "baseline":
        saving = row.savings.get(name)
        value = row.saving(name)
        if value is not None:
            values.append(("相对基准节省 / W", text(value)))
        else:
            reason = saving["reason"] if saving and saving["status"] != "available" else "缺少可用的同工况对照"
            values.append(("节省量缺失", text(reason)))
    if case["status"] != "available":
        values.append(("读数原因", text(case["reason"])))
    values.extend((("CSV SHA-256", code(case["csv_sha256"])), ("manifest SHA-256", code(case["manifest_sha256"]))))
    values.extend((label, code(case[key])) for key, label in (("csv_path", "CSV"), ("manifest_path", "manifest")) if case.get(key))
    return Html(heading + facts(values).value)


def _evidence(row, index):
    label = (f'{row.comparison["scenario_id"]}　{_speed(row.comparison["initial_speed_mps"])} km/h　'
             f'·　滚阻系数 {_coefficient(row.comparison["rolling_coefficient"])}')
    sections = join(Html("<article>" + _case_section(row, name).value + "</article>") for name in _LABELS)
    reason = row.comparison["reason"] if row.preferred == row.comparison["preferred"] else "同工况证据不完整，无法确认排序。"
    body = Html('<p class="reason">' + text(reason).value
                + '</p><div class="sources">' + sections.value + '</div>')
    return f'<div id="evidence-{index}" class="evidence">{details(label, body).value}</div>'


def render_road_load(summary: dict) -> str:
    """Present supplied, unrounded preferences and their source identities in a single document."""
    rows = _rows(summary)
    table = "".join(_summary_row(row, i) for i, row in enumerate(rows))
    evidence = "".join(_evidence(row, i) for i, row in enumerate(rows))
    states = facts((
        ("执行", text(summary["execution_status"])),
        ("记录完整性", text("完整" if summary["record_integrity_complete"] else "不完整")),
        ("数值重放", text(summary["numerical_reproduction"])),
        ("科学验证", text(summary["scientific_validation"])),
    ))
    provenance = facts((("研究身份", code(summary["study_identity"])), ("索引 SHA-256", code(summary["index_sha256"]))))
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>减重与减风阻 · 初始阻力功率对比</title><style>{_STYLE}</style></head>
<body><main>
<header><div class="line"><span>纵向设计研究</span><span>未校准研究原型</span></div>
<h1>减重与减风阻的初始阻力功率对比</h1>
{_findings(rows, summary.get("measurement_findings"))}</header>
<div class="scroll" tabindex="0" role="region" aria-label="同工况初始阻力功率节省量">
<table><caption>相对同工况基准的初始阻力功率节省量</caption>
<thead><tr><th scope="col">初速 / km/h</th><th scope="col">滚阻系数</th>
<th scope="col">减重 / W</th><th scope="col">减风阻 / W</th>
<th scope="col">领先量 / W</th><th scope="col">节省更多</th><th scope="col">工况证据</th></tr></thead>
<tbody>{table}</tbody></table></div>
<p class="note">节省量为基准功率减去方案功率。领先量为两项节省量的绝对差，判定采用未舍入数值。</p>
<div class="states">{states.value}</div>
<section><h2>原始记录</h2>
<p class="note">平路无风，沿行进方向 +X 取第 0 行。阻力功率为 −(滚动阻力 + 空气阻力) × 初速。</p>
{evidence}</section>
<footer>{provenance.value}</footer>
</main></body></html>"""
    if len(page.encode("utf-8")) > MAX_METADATA_BYTES:
        raise StudyError(ErrorCode.BUDGET, "$stdout", "road-load report exceeds bounded metadata output")
    return page


_STYLE = """
:root {
  --ink: #142c3d; --sub: #4f6471; --line: #d8e1e5; --tint: #f0f5f6;
  --teal: #006a5d; --blue: #2956a8; --amber: #93500b;
  font: 16px/1.5 "Segoe UI","Microsoft YaHei UI","PingFang SC",system-ui,sans-serif;
}
* { box-sizing: border-box }
body { margin: 0; color: var(--ink); background: #fff; font-variant-numeric: tabular-nums }
main { max-width: 72rem; margin: auto; padding: clamp(1rem,4vw,3rem) }
header { border-top: 4px solid var(--ink) }
.line { display: flex; justify-content: space-between; margin: .85rem 0 1.5rem; font-size: .87rem; font-weight: 600 }
.line span:last-child, .unknown { color: var(--amber) }
h1,h2,h3,p,dl,dd { margin: 0 }
h1 { font-size: clamp(1.7rem,4vw,2.45rem); line-height: 1.3; letter-spacing: -.025em }
.finding { max-width: 54rem; margin: .9rem 0 1.8rem; font-size: 1.1rem; line-height: 1.8 }
.scroll { overflow-x: auto }
table { border-collapse: collapse; width: 100%; min-width: 44rem; text-align: right }
caption { text-align: left; font-weight: 650; padding-bottom: .65rem }
th,td { padding: .86rem .7rem; border-bottom: 1px solid var(--line); text-align: right }
thead th { font-size: .86rem; font-weight: 600; color: var(--sub); background: var(--tint) }
tbody th,td { font-family: Consolas,"Microsoft YaHei UI",monospace }
td:nth-last-child(-n+2), th:nth-last-child(-n+2) { text-align: left; padding-left: 1.3rem; font-family: inherit }
td:last-child { font-size: .9rem; overflow-wrap: anywhere }
a { color: var(--ink); text-underline-offset: .23rem; text-decoration-color: #839ba9 }
a:hover,summary:hover { color: var(--teal) }
:focus-visible { outline: 2px solid var(--blue); outline-offset: -2px }
.lighter { color: var(--teal) }
.lower_drag { color: var(--blue) }
.note,.reason { margin: .9rem 0; color: var(--sub); font-size: .9rem; line-height: 1.65 }
.states .facts { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: .9rem; margin: 1.6rem 0 2rem; padding: 1rem 1.2rem; background: var(--tint) }
dt { color: var(--sub); font-size: .83rem }
dd,.reason,summary { overflow-wrap: anywhere }
.states dd { font-weight: 600; margin-top: .2rem }
h2 { font-size: 1.28rem }
.evidence { border-top: 1px solid var(--line); scroll-margin-block: 1rem }
.evidence:target { box-shadow: inset 3px 0 var(--teal); background: #f4f9f8 }
summary { cursor: pointer; padding: .95rem .7rem; font-weight: 600 }
.reason { margin: .1rem .7rem 1rem }
.sources { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 1.5rem; padding: 0 .7rem 1.6rem }
h3 { font-size: 1rem; margin-bottom: .6rem }
article .facts>div { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .14rem .4rem; padding: .28rem 0; font-size: .9rem }
code { font: .81rem/1.45 Consolas,ui-monospace,monospace; overflow-wrap: anywhere }
footer { border-top: 1px solid var(--ink); padding-top: .8rem }
footer .facts>div { display: grid; grid-template-columns: 7.5rem minmax(0,1fr); padding-block: .2rem }
@media screen and (max-width: 50rem) {
  .states .facts { grid-template-columns: repeat(2,minmax(0,1fr)) }
  .sources { grid-template-columns: minmax(0,1fr) }
  footer .facts>div { display: block }
  .finding { font-size: 1rem }
}
@media screen and (max-width: 47rem) {
  table { display: block; min-width: 0; text-align: left }
  caption,tbody { display: block }
  thead { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden }
  tr { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); border-top: 1px solid var(--line); padding-block: .5rem }
  tbody th,tbody td:nth-child(n) { padding: .4rem .5rem; text-align: left; border: 0; overflow-wrap: anywhere }
  [data-label]::before { content: attr(data-label); display: block; color: var(--sub); font: .8rem/1.5 system-ui,sans-serif }
  td:last-child { grid-column: 1 / -1 }
}
@media print {
  @page { margin: 12mm }
  :root { font-size: 10pt }
  main { padding: 0 }
  .scroll { overflow: visible }
  table { min-width: 0; font-size: 9pt }
  th,td,td:nth-last-child(-n+2),th:nth-last-child(-n+2) { padding: .48rem .3rem }
  tr, article, .evidence, .states { break-inside: avoid }
  h2,summary { break-after: avoid }
  details::details-content { display: block; content-visibility: visible }
  .sources { gap: 1rem }
  a { color: inherit; text-decoration: none }
}
"""
