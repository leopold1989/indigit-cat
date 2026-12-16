"""Offline presentation of one verified RD72 equivalence result; no input or solver I/O."""

from __future__ import annotations

from fractions import Fraction
from html import escape


_CSS = """
:root { color-scheme: light; --ink:#172431; --muted:#495969; --rule:#a1adba;
  --paper:#fff; --wash:#e8f1ef; --accent:#005b53; --focus:#9c4600; }
* { box-sizing:border-box; }
body { margin:0; background:var(--paper); color:var(--ink);
  font:16px/1.65 'Segoe UI','Microsoft YaHei UI','PingFang SC',system-ui,sans-serif; }
main, header, footer { max-width:78rem; margin:auto; padding:2rem clamp(1rem,4vw,3rem); }
header { padding-top:3rem; padding-bottom:1rem; }
main { padding-top:0; }
h1 { font-size:clamp(1.8rem,4vw,2.6rem); line-height:1.3; margin:.6rem 0 1rem; }
h2 { font-size:1.5rem; line-height:1.4; margin:2.5rem 0 1rem; }
h3 { font-size:1.1rem; margin:0; }
p { margin:.6rem 0 1rem; max-width:76ch; }
.eyebrow, .muted, .note { color:var(--muted); }
.eyebrow { font-size:.875rem; letter-spacing:.04em; }
.notice { background:var(--wash); padding:1rem 1.25rem; margin:1.5rem 0; }
.notice p:last-child { margin-bottom:0; }
a { color:var(--accent); text-underline-offset:.2em; }
nav { display:flex; flex-wrap:wrap; gap:.5rem 1rem; }
nav a, summary { min-height:44px; padding:.5rem 0; }
nav a { display:inline-flex; align-items:center; min-width:44px; }
:focus-visible { outline:3px solid var(--focus); outline-offset:3px; }
.skip { position:absolute; left:1rem; top:-10rem; background:var(--paper); padding:.7rem; }
.skip:focus { top:1rem; }
.overview { border-top:2px solid var(--ink); }
.power-row { display:grid; grid-template-columns:10rem 1fr 12rem; gap:1.5rem;
  align-items:center; padding:1.25rem 0; border-bottom:1px solid var(--rule); }
.speed { font-size:1.25rem; font-weight:600; }
.crr { display:block; color:var(--muted); }
.power-pair { display:grid; gap:.6rem; }
.power-line { display:grid; grid-template-columns:7rem 1fr 7.5rem; gap:.75rem; align-items:center; }
.track { height:.7rem; border-bottom:1px solid var(--rule); }
.bar { display:block; height:.7rem; background:var(--ink); min-width:1px; }
.bar.drag { background:transparent; border:2px dashed var(--ink); }
.num { font-variant-numeric:tabular-nums; font-family:Consolas,ui-monospace,monospace;
  white-space:nowrap; }
.power-line .num { text-align:right; }
.verdict { font-weight:600; }
.condition { margin-top:2rem; padding-top:1.5rem; border-top:1px solid var(--rule); }
.condition-title { display:flex; flex-wrap:wrap; gap:.25rem 1.5rem; align-items:baseline; }
.conversion { margin:1.5rem 0; }
.conversion h4 { font-size:1rem; margin:.5rem 0; }
.ledger { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); border-top:1px solid var(--rule);
  border-bottom:1px solid var(--rule); margin:.75rem 0; }
.ledger > div { padding:1rem 1rem 1rem 0; }
.ledger dt { font-size:.875rem; color:var(--muted); }
.ledger dd { margin:.35rem 0 0; font-size:1.15rem; }
.direction { display:block; font:600 .875rem/1.6 'Segoe UI','Microsoft YaHei UI',sans-serif; }
.flow { font-size:.875rem; color:var(--muted); }
.note { font-size:.875rem; }
details { border-top:1px solid var(--rule); margin-top:1rem; }
summary { cursor:pointer; font-weight:600; }
code { font: .875rem/1.6 Consolas,ui-monospace,monospace; overflow-wrap:anywhere; }
.identity { margin:.75rem 0; }
.identity dt { color:var(--muted); font-size:.875rem; }
.identity dd { margin:0 0 .75rem; overflow-wrap:anywhere; }
.scroll { overflow-x:auto; margin:1rem 0; }
table { border-collapse:collapse; width:100%; font-size:.875rem; }
caption { text-align:left; font-weight:600; padding:.5rem 0; }
th, td { border-bottom:1px solid var(--rule); text-align:left; padding:.6rem .75rem; vertical-align:top; }
th { font-weight:600; }
td.num { text-align:right; }
footer { border-top:2px solid var(--ink); font-size:.875rem; }
@media (max-width:64rem) {
  .power-row { grid-template-columns:8rem 1fr; gap:1rem; }
  .verdict { grid-column:2; font-size:.875rem; }
  .power-line { grid-template-columns:6.5rem 1fr 7rem; gap:.5rem; }
}
@media (max-width:40rem) {
  header { padding-top:1.5rem; }
  .power-row { grid-template-columns:1fr; gap:.5rem; }
  .crr { display:inline; margin-left:.75rem; }
  .verdict { grid-column:1; }
  .power-line { grid-template-columns:6.3rem minmax(1rem,1fr) 6.7rem; font-size:.875rem; }
  .ledger { grid-template-columns:1fr; }
  .ledger > div { display:grid; grid-template-columns:7rem 1fr; gap:.5rem; padding:.75rem 0; }
  .ledger > div + div { border-top:1px solid var(--rule); }
  .ledger dd { margin:0; font-size:1.05rem; text-align:right; }
  .notice { padding:1rem; }
}
@media print {
  @page { margin:15mm; }
  body { font-size:10pt; }
  header, main, footer { max-width:none; padding:.5rem 0; }
  nav, .skip, .scroll-hint { display:none; }
  details > * { display:block !important; }
  summary { list-style:none; }
  .scroll { overflow:visible; }
  .condition { break-before:auto; }
  .conversion, .power-row, .identity { break-inside:avoid; }
  .ledger { grid-template-columns:repeat(3,minmax(0,1fr)); }
  .ledger > div { display:block; border:0 !important; }
  .ledger dd { text-align:left; }
  .notice { background:transparent; border:1px solid var(--rule); }
  h2, h3, h4 { break-after:avoid; }
}
"""


def _text(value) -> str:
    return escape(str(value), quote=True)


def _number(value, places: int, *, exact: str | None = None) -> str:
    """Display rounding only. Never turn a nonzero quantity into an apparent zero."""
    nonzero = Fraction(exact) != 0 if exact is not None else value != 0
    if nonzero and round(abs(value), places) == 0:
        return "&lt;" + format(10 ** -places, f".{places}f")
    return format(abs(value) if exact is not None else value, f",.{places}f")


def _value(parent, key, unit, places, *, exact=None) -> str:
    value = parent[key]
    return (f'<span class="num" data-field="{_text(key)}" data-value="{_text(value)}">'
            f'{_number(value, places, exact=exact)} <span>{unit}</span></span>')


def _extra(point, suffix, unit, places) -> str:
    key = "signed_extra_reduction_" + suffix
    direction = point["extra_direction"]
    words = {"additional_reduction": "还需多减", "less_reduction": "可以少减", "tie": "无需追加"}[direction]
    value = _value(point, key, unit, places, exact=point["exact_rationals"][key])
    return f'<span class="direction" data-direction="{direction}">{words}</span>{value}'


def _verdict(row) -> str:
    # The calculator compares exact Fractions before serialization/display rounding.
    direction = row["mass_to_match_original_cda"]["extra_direction"]
    return {"additional_reduction": "降低 CdA 节省更多", "less_reduction": "减重节省更多",
            "tie": "两项节省相同"}[direction]


def _power_row(row, maximum) -> str:
    lines = []
    for key, label, style in (("original_mass_saving_W", "■ 单独减重", ""),
                              ("original_cda_saving_W", "▱ 单独降 CdA", " drag")):
        width = row[key] / maximum * 100
        lines.append(f'<div class="power-line"><span>{label}</span>'
                     f'<span class="track" aria-hidden="true"><span class="bar{style}" '
                     f'style="width:{width:.6f}%"></span></span>{_value(row, key, "W", 3)}</div>')
    speed = _number(row["initial_speed_mps"] * 3.6, 0)
    return (f'<div class="power-row" data-scenario="{_text(row["scenario_id"])}">'
            f'<div><span class="speed">{speed} km/h</span><span class="crr">Crr '
            f'{row["rolling_coefficient_1"]:.3f}</span></div><div class="power-pair">'
            + "".join(lines) + f'</div><div class="verdict">{_verdict(row)}</div></div>')


def _conversion(row, kind) -> str:
    mass = kind == "mass_to_match_original_cda"
    point = row[kind]
    suffix, unit, places = ("mass_kg", "kg", 3) if mass else ("cda_m2", "m²", 6)
    heading = "用单独减重，匹配原降 CdA 提案" if mass else "用单独降 CdA，匹配原减重提案"
    power_key = "original_cda_saving_W" if mass else "original_mass_saving_W"
    original_key = "original_mass_reduction_kg" if mass else "original_cda_reduction_m2"
    fixed_key, fixed_unit = ("fixed_cda_m2", "m²") if mass else ("fixed_mass_kg", "kg")
    target_name = "目标质量" if mass else "目标 CdA"
    adjustment = "只调整质量，CdA 固定为" if mass else "只调整 CdA，质量固定为"
    total_key, target_key = "total_reduction_" + suffix, "target_" + suffix
    return (f'<section class="conversion" data-conversion="{kind}"><h4>{heading}</h4>'
            f'<p class="flow">同样节省 {_value(row, power_key, "W", 3)}，'
            f'{adjustment} {_text(point[fixed_key])} {fixed_unit}。</p>'
            '<dl class="ledger"><div><dt>① 总共减少</dt><dd>'
            f'{_value(point, total_key, unit, places)}</dd></div>'
            f'<div><dt>② 对比当前提案<br>{_value(row, original_key, unit, places)}</dt>'
            f'<dd>{_extra(point, suffix, unit, places)}</dd></div>'
            f'<div><dt>③ 最后{target_name}</dt><dd>{_value(point, target_key, unit, places)}'
            '</dd></div></dl></section>')


def _audit(row, result) -> str:
    identity = [("工况 ID", row["scenario_id"]), ("研究 ID", result["study_id"]),
                ("研究内容身份 SHA-256", result["study_identity"]),
                ("实际输入文件字节 SHA-256", result["input_sha256"]),
                ("模型 / 动力", result["model"] + " / " + result["powertrain"]),
                ("模型版本", row["model_version"]), ("CSV schema（计划身份，未读取记录）", row["csv_schema"])]
    identity.extend(("计划 case ID · " + name, case_id) for name, case_id in row["case_ids"].items())
    identities = "".join(f'<dt>{_text(label)}</dt><dd><code>{_text(value)}</code></dd>' for label, value in identity)
    quantities = []
    for kind, label, suffix, unit in (("mass_to_match_original_cda", "减重匹配降 CdA", "mass_kg", "kg"),
                                      ("cda_to_match_original_mass", "降 CdA 匹配减重", "cda_m2", "m²")):
        point = row[kind]
        for prefix, name in (("total_reduction_", "总降幅"), ("signed_extra_reduction_", "有符号追加量"),
                             ("target_", "绝对目标")):
            key = prefix + suffix
            quantities.append(f'<tr><th scope="row">{label} · {name} [{unit}]</th>'
                              f'<td><code>{_text(point[key])}</code></td>'
                              f'<td><code>{_text(point["exact_rationals"][key])}</code></td></tr>')
        quantities.append(f'<tr><th scope="row">{label} · 声明范围 [{unit}]</th>'
                          f'<td colspan="2">范围为 <code>{_text(point["declared_target_range"])}</code>，'
                          f'来源为 <code>{_text(point["range_source"])}</code>。<br>'
                          f'精确判定为 <code>{_text(point["target_range_relation"])}</code>，'
                          f'范围内标记为 {_text(point["target_in_declared_range"])}，'
                          f'设计点状态为 <code>{_text(point["point_status"])}</code>。</td></tr>')
    return ('<details><summary>核对计划身份、原值与声明范围</summary>'
            f'<dl class="identity">{identities}</dl>'
            f'<p class="note">实际初速 {_text(row["initial_speed_mps"])} m/s，Crr '
            f'{_text(row["rolling_coefficient_1"])}（无量纲），空气密度 '
            f'{_text(row["air_density_kg_m3"])} kg/m³。精确功率恒等式残差 '
            f'<code>{_text(row["exact_power_residuals_W"])}</code> W，仅为公式一致性。</p>'
            '<p class="note scroll-hint">窄屏可横向滚动核对表。</p>'
            '<div class="scroll" tabindex="0" role="region" aria-label="原值与精确有理数核对表">'
            '<table><caption>JSON 原值与舍入前精确值</caption><thead><tr>'
            '<th scope="col">量与单位</th><th scope="col">JSON 数值</th><th scope="col">精确有理数</th>'
            '</tr></thead><tbody>' + "".join(quantities) + '</tbody></table></div>'
            '<p class="note">声明范围是输入约束，范围内不等于车辆可制造或实车可行。'
            '以上均为未运行的解析设计点。</p></details>')


def render_html(result: dict) -> str:
    """Render only a successful, already validated analyze snapshot, without rereading it."""
    if result["command_status"] != "ok":
        raise ValueError("a successful equivalence snapshot is required")
    rows = sorted(result["scenarios"], key=lambda row: (row["initial_speed_mps"], row["rolling_coefficient_1"]))
    maximum = max(row[key] for row in rows for key in ("original_mass_saving_W", "original_cda_saving_W"))
    overview = "".join(_power_row(row, maximum) for row in rows)
    conditions = []
    for index, row in enumerate(rows, 1):
        conditions.append(f'<article class="condition" id="condition-{index}" data-scenario="{_text(row["scenario_id"])}">'
                          f'<div class="condition-title"><h3>{_number(row["initial_speed_mps"] * 3.6, 0)} km/h'
                          f' · Crr {row["rolling_coefficient_1"]:.3f}</h3><code>{_text(row["scenario_id"])}</code></div>'
                          + _conversion(row, "mass_to_match_original_cda")
                          + _conversion(row, "cda_to_match_original_mass") + _audit(row, result) + '</article>')
    formulae = "".join(f'<dt>{_text(key)}</dt><dd><code>{_text(value)}</code></dd>'
                       for key, value in result["formulae"].items())
    constants = "".join(f'<dt>{_text(key)}</dt><dd><code>{_text(value)}</code></dd>'
                        for key, value in result["constants"].items())
    limitations = "".join(f'<li>{_text(value)}</li>' for value in result["limitations"])
    return ('<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>减重与降 CdA · 等效设计比较</title><style>{_CSS}</style></head><body>'
            '<a class="skip" href="#main">跳至比较内容</a><header>'
            '<div class="eyebrow">公开假设输入 / 离线解析报告</div>'
            '<h1>把同样的功率节省<br>换算成另一项设计目标</h1>'
            '<p>比较单独减重与单独降低阻力面积 CdA。先看原提案的初始阻力功率节省，'
            '再将同一节省量换算为另一项的总降幅、追加量和绝对目标。</p>'
            '<div class="notice"><strong>未校准研究原型 · assumed / analytical / unvalidated</strong>'
            '<p>只适用于初始平路、正车速、无风滑行，驱动与制动为零。两项分别改变，不能合并为联合改造。'
            '设计点未运行。数值来自输入参数的解析换算，未做原生重放、实车测量或科学验收。</p></div>'
            '<nav aria-label="报告章节"><a href="#savings">原提案节省</a><a href="#equivalence">等效换算</a>'
            '<a href="#sources">来源与限制</a></nav></header><main id="main">'
            '<section id="savings"><h2>01 / 原提案能节省多少</h2>'
            '<p>■ 单独减重 50 kg，▱ 单独降低 CdA 0.03 m²。两种提案均相对质量 1600 kg、CdA 0.65 m² 的同一基准。</p>'
            '<p class="note">四个工况使用相同的功率尺度（W）。实条与虚框辅助阅读，'
            '比较结论沿用舍入前的精确方向。</p>'
            f'<div class="overview">{overview}</div></section>'
            '<section id="equivalence"><h2>02 / 换成另一项，目标是什么</h2>'
            '<p>每个工况有两条独立换算路径，依次列出总降幅、相对当前提案多减或少减的量、减少后的绝对目标。'
            'kg 与 m² 分开表达。</p>'
            + "".join(conditions) + '</section>'
            '<section id="sources"><h2>03 / 来源与限制</h2>'
            f'<dl class="identity"><dt>研究 ID</dt><dd><code>{_text(result["study_id"])}</code></dd>'
            f'<dt>研究内容身份</dt><dd><code>{_text(result["study_identity"])}</code></dd>'
            f'<dt>实际输入文件 SHA-256</dt><dd><code>{_text(result["input_sha256"])}</code></dd>'
            f'<dt>结果 schema / 标签 / 科学状态</dt><dd><code>{_text(result["schema"])} / '
            f'{_text(result["labels"])} / {_text(result["scientific_validation"])}</code></dd>'
            f'<dt>数值基础</dt><dd><code>{_text(result["numeric_basis"])}</code></dd>'
            f'<dt>适用范围</dt><dd>{_text(result["scope"])}</dd>'
            f'<dt>本次原生调用次数</dt><dd>{_text(result["native_invocations"])}</dd></dl>'
            '<p>全部物理输入为 assumed，科学状态为 unvalidated。未读取 CSV、manifest 或私有研究目录。'
            '不推断轨迹、累计能量、油耗、电池、SOC、制造可行性或实车精度。</p>'
            '<p>正文功率与质量保留 3 位小数，CdA 保留 6 位。非零而不足显示精度时用“&lt;”表示量级，'
            '精确零标为 0。追加方向沿用舍入前判定。展开核对区保留 JSON 原值与精确有理数。</p>'
            f'<details><summary>核对既有公式、常量和原始限制</summary><dl class="identity">{formulae}{constants}</dl>'
            f'<ul>{limitations}</ul></details></section></main>'
            '<footer>报告来自公开假设输入的一次校验结果，可离线保存与打印。打印包含展开核对区。<br>'
            '解析报告不构成车辆验证，独立复核另行记录。</footer></body></html>\n')
