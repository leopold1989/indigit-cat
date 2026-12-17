"""Chinese, passive HTML view of the frozen RD72 all-case target result."""

from __future__ import annotations

from decimal import Context, Decimal, localcontext
from fractions import Fraction
from html import escape
from pathlib import Path

from tools.qa.rd72_all_case_targets import all_case_targets

MAX_HTML_BYTES = 131_072
_DIRECTIONS = ("mass_against_unchanged_lower_drag", "cda_against_unchanged_lighter")
_STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #17232e;
  background: #edf0f2; line-height: 1.5; }
* { box-sizing: border-box; }
body { margin: 0; padding: 1.25rem; }
main { max-width: 90rem; margin: auto; background: white; padding: clamp(1rem,3vw,3rem); }
h1 { font-size: clamp(1.35rem,3vw,2.25rem); line-height: 1.25; margin: .3rem 0 .5rem; }
h2 { margin-top: 2rem; border-top: 2px solid #526978; padding-top: 1rem; }
h3 { font-size: 1.2rem; margin: 0 0 1rem; }
p { max-width: 75ch; }
.eyebrow, small { color: #415667; }
header p { margin: .3rem 0; }
.target-overview { margin-top: 1rem; }
.target-matrix { max-width: 54rem; }
.target-head, .target-direction { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); }
.target-head { border-bottom: 2px solid #526978; }
.target-head > div { padding: .5rem; font-weight: 650; }
.target-head > div > span { display: block; font-weight: 400; }
.target-direction { border-bottom: 1px solid #a2aeb7; }
.target-direction-label { padding: .5rem .5rem 0; }
.target-choice { min-width: 0; padding: .35rem .5rem .65rem; }
.target-choice.primary { background: #eef5f6; }
.target-choice .target { display: block; font-size: 1.8rem; line-height: 1.25; }
.target-choice .target code { font-family: inherit; }
.target-power { margin: .25rem 0 0; }
.target-power .number { white-space: normal; }
.target-overview p { max-width: none; }
.evidence-detail { margin-top: 0; }
.compare { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 2rem; }
article { min-width: 0; border-top: 1px solid #a2aeb7; padding-top: 1rem; }
dl { margin: 0; }
dt { font-weight: 650; margin-top: .8rem; }
dd { margin: .15rem 0 .75rem; }
.target { font-size: 1.7rem; font-weight: 750; color: #124b61; }
code { font-family: ui-monospace, monospace; overflow-wrap: anywhere; }
small { display: block; font-size: .8rem; overflow-wrap: anywhere; }
.number { font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.notice { border-left: 4px solid #526978; padding-left: 1rem; }
details { margin: 1rem 0; }
summary { cursor: pointer; font-weight: 650; padding: .5rem 0; }
:focus-visible { outline: 3px solid #075c8f; outline-offset: 4px; }
.scroll { overflow-x: auto; border: 1px solid #a2aeb7; padding: .4rem; }
table { border-collapse: collapse; width: 100%; min-width: 58rem; font-size: .9rem; }
caption { text-align: left; font-weight: 650; margin-bottom: .6rem; }
th, td { border-bottom: 1px solid #b6c0c7; padding: .6rem; vertical-align: top; text-align: left; }
th { background: #edf0f2; }
td { max-width: 20rem; overflow-wrap: anywhere; }
.identity { overflow-wrap: anywhere; }
@media (max-width: 48rem) { body { padding: .4rem; } .compare { grid-template-columns: 1fr; gap: 1rem; } }
@media (forced-colors: active) { main, th, .target-choice.primary { background: Canvas; } .target, small { color: CanvasText; }
  article, .scroll, .notice { border-color: CanvasText; } :focus-visible { outline-color: Highlight; } }
@media print { :root, body, main, .target-choice.primary { background: white; color: black; } body, main { padding: 0; }
  .compare { display: block; } .target, small { color: black; } .scroll { overflow: visible; border: 0; }
  table { min-width: 0; font-size: 8pt; table-layout: fixed; } th, td { padding: .2rem; }
  details::details-content { display: block; content-visibility: visible; height: auto; }
  details > :not(summary) { display: block !important; } h2, h3, dt { break-after: avoid; }
  tr { break-inside: avoid; } }
"""


def _text(value: object) -> str:
    return escape(str(value), quote=True)


def _quantity(value: Fraction | None, unit: str = "", *, exact: bool = True) -> str:
    if value is None:
        return "未提供（不是 0）"
    with localcontext(Context(prec=8)):
        preview = format(Decimal(value.numerator) / Decimal(value.denominator), ".8g")
    approximate = Fraction(Decimal(preview)) != value
    label = ("约 " if approximate else "") + preview
    shown = f'<span class="number">{_text(label)} {_text(unit)}</span>'
    if exact:
        shown += f'<small>精确：<code>{_text(value)}</code> {_text(unit)}</small>'
    return shown


def _summary_quantity(value: Fraction | None, unit: str) -> str:
    return _quantity(value, unit, exact=False)


def _sign(value: Fraction) -> str:
    return "正（严格更低）" if value > 0 else "负（未达）" if value < 0 else "零（相等，未达）"


def _conditions(row: dict, *, exact: bool = True) -> str:
    return ("车速 " + _quantity(row["speed_m_s"], "m/s", exact=exact)
            + "；滚阻系数 Crr " + _quantity(row["crr"], "1", exact=exact)
            + "；密度 " + _quantity(row["density_kg_m3"], "kg/m³", exact=exact))


def _row_evidence(design: dict, label: str) -> str:
    rows = []
    for row in design["rows"]:
        identity = "".join(f'<small>{_text(name)}：<code>{_text(value)}</code></small>'
                           for name, value in row["plan_case_ids"].items())
        margin = row["power_margin_W"]
        verdict = "未提供" if margin is None else _sign(margin)
        rows.append(
            '<tr><th scope="row">' + _text(row["scenario_id"])
            + ("<br>控制开界" if row["controls_intersection"] else "")
            + identity + "</th><td>" + _conditions(row)
            + "；计划原密度 " + _quantity(row["plan_density_kg_m3"], "kg/m³")
            + "</td><td>目标 &lt; " + _quantity(row["critical_absolute_target"], design["unit"])
            + "</td><td>" + _quantity(row["candidate_power_W"], "W")
            + "</td><td>" + _quantity(row["opponent_power_W"], "W")
            + "</td><td>" + _text(verdict) + _quantity(margin, "W") + "</td></tr>"
        )
    return (f'<details><summary>展开逐行证据（{len(rows)} 行）</summary>'
            '<p>表格可横向滚动；键盘可聚焦下方容器。全部 SI 数值附精确分数。'
            '压力测试仍引用原计划 case 身份，并未新增执行。</p>'
            f'<div class="scroll" role="region" tabindex="0" aria-label="{_text(label)}逐行证据，可横向滚动">'
            f'<table><caption>{_text(label)}：候选对未改对手</caption><thead><tr>'
            '<th scope="col">工况与计划身份</th><th scope="col">SI 条件</th>'
            '<th scope="col">严格开界</th><th scope="col">候选功率</th>'
            '<th scope="col">对手功率</th><th scope="col">对手减候选余量</th>'
            '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div></details>')


def _design(design: dict, label: str) -> str:
    mass = design["parameter"] == "mass-kg"
    title = "只改质量" if mass else "只改阻力面积 CdA"
    fixed_key, fixed_unit = ("fixed_cda_m2", "m²") if mass else ("fixed_mass_kg", "kg")
    fixed_label = "CdA" if mass else "质量"
    opponent_key = "opponent_cda_m2" if mass else "opponent_mass_kg"
    opponent_label = "CdA" if mass else "质量"
    opponent_unit = "m²" if mass else "kg"
    unit = "kg" if mass else "m²"
    target = design["representable_target"]
    if target is None or design["target_token"] is None:
        target_html = '<strong>无可表示目标</strong>（不是零；不填回基准或当前覆盖值）'
    else:
        target_html = f'<strong class="target"><code>{_text(design["target_token"])}</code> {unit}</strong>'
    low, high = design["declared_range"]
    control = next(row for row in design["rows"]
                   if row["scenario_id"] == design["controlling_scenario_id"]
                   and row["density_kg_m3"] == design["controlling_density_kg_m3"])
    fields = [
        ("绝对目标（精确十进制 token）", target_html),
        ("原基准 → 当前覆盖值（override）", _summary_quantity(design["baseline"], unit)
         + " → " + _summary_quantity(design["previous_override"], unit)),
        ("相对基准的减量", _summary_quantity(design["reduction_from_baseline"], unit)),
        ("保持与比较对象", "候选 <code>" + _text(design["candidate_id"]) + "</code> 的 "
         + fixed_label + " 固定为 " + _summary_quantity(design[fixed_key], fixed_unit)
         + "；未改对手 <code>" + _text(design["opponent_candidate_id"]) + "</code> 的 "
         + opponent_label + " 保持原覆盖值 " + _summary_quantity(design[opponent_key], opponent_unit)
         + "；另一参数保持原基准。"),
        ("合法范围与教学格", "闭区间 [" + _summary_quantity(low, unit) + ", " + _summary_quantity(high, unit)
         + "]；格宽 " + _summary_quantity(design["step"], unit)
         + "，从 0 对齐。目标须低于基准、不同于当前覆盖值，并可精确写回 JSON。合法不等于性能达标。"),
        ("最紧开界与控制行", "绝对目标必须严格 &lt; "
         + _summary_quantity(design["critical_absolute_target"], unit)
         + "；相等也失败，精确开界见逐行证据。控制行 <code>" + _text(control["scenario_id"])
         + "</code>：" + _conditions(control, exact=False)),
    ]
    worst = design["worst_margin"]
    if worst is None:
        fields.append(("最小正余量", "无目标，未提供余量（不是 0）。"))
    else:
        fields.append(("最小正余量（对手减候选）", _summary_quantity(worst["margin_W"], "W")
                       + "；" + _sign(worst["margin_W"]) + "；工况 <code>" + _text(worst["scenario_id"])
                       + "</code>，密度 " + _summary_quantity(worst["density_kg_m3"], "kg/m³")))
    less = design["one_grid_less"]
    if less is None:
        fields.append(("少改一格", "无目标，未提供相邻格证据。"))
    else:
        syntax = "合法" if less["syntactic_exclusion"] is None else "拒绝：" + _text(less["syntactic_exclusion"])
        performance = "未达" if less["performance_not_met"] else "达到严格降低"
        fields.append(("少改一格为何不够", '<code>' + _text(less["target_token"]) + "</code> " + unit
                       + "；合法性：" + syntax + "；性能：" + performance
                       + "；相等失败证据：" + ("有" if less["equality_fails"] else "无")
                       + "。最差余量 " + _quantity(less["worst_margin_W"], "W")
                       + "；" + _sign(less["worst_margin_W"]) + "，工况 <code>" + _text(less["scenario_id"])
                       + "</code>，密度 " + _quantity(less["density_kg_m3"], "kg/m³")))
    body = "".join("<dt>" + key + "</dt><dd>" + value + "</dd>" for key, value in fields)
    return '<article><h3>' + title + '</h3><dl>' + body + '</dl>' + _row_evidence(design, label + title) + '</article>'


def _overview_choice(design: dict, *, primary: bool) -> str:
    """Present one upstream target and the extent of its existing power rows."""
    unit = design["unit"]
    if design["representable_target"] is None or design["target_token"] is None:
        target = '<strong>无可表示目标</strong>（不是零）'
    else:
        target = '<strong class="target"><code>' + _text(design["target_token"]) + '</code> ' + _text(unit) + '</strong>'
    powers = [row["candidate_power_W"] for row in design["rows"]]
    if not powers or any(value is None for value in powers):
        power = "初始功率范围缺失（不是 0）"
    else:
        power = ("初始功率 W<br>" + _summary_quantity(min(powers), "")
                 + " – " + _summary_quantity(max(powers), ""))
    return ('<div role="cell" class="target-choice' + (' primary' if primary else '') + '">'
            + target + '<p class="target-power">' + power + '</p></div>')


def _overview(result: dict) -> str:
    nominal = result["apertures"]["nominal_density"]
    stress = result["apertures"]["declared_density_stress"]
    densities = ["、".join(_summary_quantity(value, "") for value in aperture["densities_kg_m3"])
                 for aperture in (nominal, stress)]
    rows = []
    for name, title in zip(_DIRECTIONS, ("质量 kg", "CdA m²")):
        design = nominal["designs"][name]
        rows.append('<div role="rowgroup"><div role="row" class="target-direction-label"><div role="rowheader" aria-colspan="2"><strong>'
                    + title + '</strong> · 对手 <code>' + _text(design["opponent_candidate_id"])
                    + '</code></div></div><div role="row" class="target-direction">' + _overview_choice(design, primary=True)
                    + _overview_choice(stress["designs"][name], primary=False) + '</div></div>')
    return ('<section class="target-overview" aria-label="四个独立单项目标">'
            '<div class="target-matrix" role="table" aria-label="目标与初始阻力功率范围">'
            '<div class="target-head" role="row"><div role="columnheader">名义密度'
            '<span>' + densities[0] + ' kg/m³</span></div><div role="columnheader">假设密度两端'
            '<span>' + densities[1] + ' kg/m³</span></div></div>' + "".join(rows)
            + '</div></section>')


def render_target_sheet(path: Path | str) -> bytes:
    """Read the frozen local pilot once upstream; return bounded UTF-8 HTML bytes.

    Upstream refusals propagate unchanged. No persistence, CLI or new target math.
    """
    result = all_case_targets(path)
    sections = []
    for key, title, explanation in (
        ("nominal_density", "先看名义密度", "名义提案读取这一栏。密度取冻结基准值。"),
        ("declared_density_stress", "再看密度两端压力测试", "两端只是声明范围的教学检查，不是实测不确定度、概率或额外执行。"),
    ):
        aperture = result["apertures"][key]
        densities = "、".join(_quantity(item, "kg/m³") for item in aperture["densities_kg_m3"])
        sections.append('<section><h2>' + title + '</h2><details class="evidence-detail"><summary>查看完整判断与逐行证据</summary><p>' + explanation + '</p><p>采用密度：'
                        + densities + '</p><div class="compare">'
                        + "".join(_design(aperture["designs"][name], title) for name in _DIRECTIONS)
                        + '</div></details></section>')
    identity = ('<details class="identity"><summary>展开输入身份与来源</summary><dl>'
                '<dt>原始文件字节 SHA-256（包括换行）</dt><dd><code>'
                + _text(result["original_identity"]["source_sha256"]) + '</code></dd>'
                '<dt>规范定义内容身份（与文件摘要不同）</dt><dd><code>'
                + _text(result["canonical_identity"]["study_identity"]) + '</code></dd>'
                '<dt>研究 ID</dt><dd>' + _text(result["canonical_identity"]["study_id"]) + '</dd>'
                '<dt>重力常数</dt><dd>' + _quantity(result["constants"]["gravity_mps2"], "m/s²")
                + _text(result["constants"]["gravity_source"]) + '；来源 '
                + _text(result["constants"]["gravity_provenance"]) + '</dd></dl></details>')
    document = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>四工况单变量目标比较</title><style>' + _STYLE + '</style></head><body><main>'
                '<header><p class="eyebrow"><code>'
                + _text(result["scientific_validation"]) + '</code> · 未校准研究原型</p>'
                '<h1>四工况，单项改到多少</h1>'
                '<p>每次只改一项，与未改对手独立比较；不能合并成双变量方案。</p></header>'
                + _overview(result)
                + '<p>来源 <code>' + _text(result["source"]) + '</code> · 结果 <code>'
                + _text(result["results"]) + '</code>。只比较初始阻力功率，不代表行程能耗。'
                '名义列用于提案；右列仅为假设密度的教学压力测试。</p>'
                + "".join(sections) + '<section><h2>解释与边界</h2>'
                '<p>四个目标分别是在固定教学格上改变量最小的一格，且所有受检行的初始阻力功率严格更低。</p>'
                '<p>覆盖值（override）是当前单项提案；token 是可原样写回 JSON 的精确十进制数字。'
                '开界必须严格低于临界值，相等也失败。“少改一格”表示向原基准退回一个教学格，'
                '逐项保留其合法性和性能失败依据。</p>'
                '<p>只比较初始瞬间：legacy、平路、静风、正车速、零油门与制动。'
                '两车共用各行车速、滚阻和密度。余量单位 W，正值表示候选严格更低；零也失败。'
                '“约”为显示值，分数才是精确依据；显示舍入不参与判决。</p>'
                '<p>密度升高使质量方向的临界更紧；密度降低使 CdA 方向的临界更紧。'
                '这里只检查冻结声明的两个端点，逐行证据同时保留原计划密度。</p>'
                '<p>接收层沿用冻结 pilot 的身份校验与拒绝；本页只展示既有精确结果。'
                '页面生成不代表运行或重放，不授权新预算，不改输入。'
                '不能据此宣称全域最优、制造可行、真实能耗或已验证。</p>'
                + identity + '</section></main></body></html>')
    payload = document.encode("utf-8", errors="strict")
    if len(payload) > MAX_HTML_BYTES:
        raise ValueError("target sheet exceeds 128 KiB")
    return payload
