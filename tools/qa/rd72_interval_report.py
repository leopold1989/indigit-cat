"""Offline presentation of a successful RD72 interval snapshot; no input I/O."""

from __future__ import annotations

from fractions import Fraction
from html import escape


_CSS = """
:root { color-scheme:light; --ink:#182b35; --muted:#4b5d66; --rule:#aab9be;
  --accent:#00655c; --wash:#ecf4f1; --warn:#7b4000; }
* { box-sizing:border-box; }
body { margin:0; color:var(--ink); background:#fff;
  font:16px/1.7 'Segoe UI','Microsoft YaHei UI',system-ui,sans-serif; }
header,main,footer { max-width:74rem; margin:auto; padding:1.5rem clamp(1rem,4vw,3rem); }
header { padding-top:3rem; padding-bottom:0; }
h1 { font-size:clamp(1.9rem,4vw,2.8rem); line-height:1.3; margin:.6rem 0 1rem; }
h2 { font-size:1.5rem; line-height:1.4; margin:0 0 1rem; }
h3 { font-size:1.2rem; line-height:1.5; margin:0; }
p { margin:.6rem 0 1rem; max-width:78ch; }
a { color:var(--accent); text-underline-offset:.2em; }
nav { display:flex; gap:.5rem 1.5rem; flex-wrap:wrap; }
nav a { padding:.6rem 0; min-height:44px; }
:focus-visible { outline:3px solid var(--warn); outline-offset:3px; }
.skip { position:absolute; top:-10rem; background:white; padding:.6rem; }
.skip:focus { top:1rem; }
.eyebrow,.muted { color:var(--muted); font-size:.9rem; }
.notice { background:var(--wash); border-left:4px solid var(--accent); padding:1rem 1.25rem; margin:1.5rem 0; }
.notice p:last-child { margin-bottom:0; }
.decision { border-top:2px solid var(--ink); padding-top:1.25rem; }
.decision strong { font-size:1.35rem; }
section { margin-bottom:3rem; }
.speed { border-top:1px solid var(--rule); padding:1.5rem 0; }
.speed-head { display:flex; justify-content:space-between; align-items:baseline; gap:.5rem 2rem; flex-wrap:wrap; }
.status { font-weight:600; }
.critical { margin:.75rem 0; }
.outside { color:var(--warn); font-weight:600; }
code,.num { font-family:Consolas,ui-monospace,monospace; font-variant-numeric:tabular-nums;
  overflow-wrap:anywhere; word-break:normal; }
.axis { position:relative; height:2rem; margin:1.5rem 0 .2rem; border-bottom:2px solid var(--ink); }
.band { position:absolute; bottom:0; height:1rem; border:2px solid var(--accent);
  background:repeating-linear-gradient(135deg,transparent,transparent 3px,#d3e5df 3px,#d3e5df 5px); }
.point { position:absolute; bottom:0; height:1.5rem; border-left:3px solid var(--accent); }
.critical-mark { position:absolute; bottom:-.3rem; height:2.3rem; border-left:2px dashed var(--ink); }
.axis-ends { display:flex; justify-content:space-between; gap:1rem; font-size:.85rem; }
.legend { font-size:.85rem; color:var(--muted); }
.directions { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:1rem;
  padding:.75rem 0; border-bottom:1px solid var(--rule); font-size:.9rem; }
.directions span { display:block; font-weight:600; }
.endpoints { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1.5rem; margin-top:1.25rem; }
.endpoint { min-width:0; background:#f5f7f7; padding:1rem; }
.endpoint h4 { font-size:1rem; margin:0 0 .5rem; }
.bound { display:block; margin:.35rem 0 .75rem; }
dl { margin:.5rem 0; }
.powers > div { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:.75rem; padding:.3rem 0; }
dt { color:var(--muted); }
dd { margin:0; min-width:0; }
.powers dd { text-align:right; }
.identity dd { margin:.25rem 0 1rem; overflow-wrap:anywhere; }
.formula { padding:.75rem 1rem; border:1px solid var(--rule); }
footer { border-top:2px solid var(--ink); color:var(--muted); font-size:.9rem; }
@media(max-width:40rem) {
  header { padding-top:1.5rem; }
  .endpoints,.directions { grid-template-columns:1fr; gap:.75rem; }
  .directions > div + div { border-top:1px dotted var(--rule); padding-top:.5rem; }
  .notice { padding:1rem; }
}
@media print {
  @page { margin:15mm; }
  body { font-size:10pt; }
  header,main,footer { max-width:none; padding:1rem 0; }
  nav,.skip { display:none; }
  .endpoint,.decision,.formula { break-inside:avoid; }
  .axis { print-color-adjust:exact; }
}
"""

_CHOICE = {"lower_drag": "降风阻方案", "lighter": "减重方案", "tie": "两方案并列"}
_RELATION = {
    "crosses": ("区间内会反转", "假设区间跨越临界值；不同滚阻实测值可能改变选型，优先补测该速度的滚阻。"),
    "strictly one side": ("区间内稳定", "整个假设区间严格位于临界值同一侧，区间内选型不变。"),
    "touches boundary": ("端点触碰临界", "一端恰为真并列，其余同侧；对端点并列敏感，但区间内部没有排序反转。"),
    "only tie": ("仅真并列", "零宽假设区间恰为临界单点；两方案节省功率相等。"),
    "unknown": ("区间未知", "未提供假设区间，只能保留条件判断；不能据此确定补测优先级。"),
}


def _text(value) -> str:
    return escape(str(value), quote=True)


def _power(value: float) -> str:
    # Formatting never determines a winner, a tie, or interval membership.
    return _text(format(value, ".8g")) + " W"


def _speed_label(label: str) -> str:
    # Frozen pilot's nominal labels are presentation only, never calculation inputs.
    return _text({"v60": "60 km/h（v60）", "v100": "100 km/h（v100）"}.get(label, label))


def _axis(row: dict, result: dict) -> str:
    domain = result["declared_crr_range"]
    lo, hi = Fraction(str(domain["min"])), Fraction(str(domain["max"]))
    interval = result["crr_interval"]
    marks, note = [], "未给假设区间，图上不绘制区间。"
    if interval is not None:
        left, right = Fraction(interval["min_text"]), Fraction(interval["max_text"])
        x = float(100 * (left - lo) / (hi - lo))
        width = float(100 * (right - left) / (hi - lo))
        if width < .5:
            marks.append(f'<span class="point" style="left:{x:.12g}%"></span>')
            note = ("零宽区间：单点假设。" if left == right else
                    "区间极窄：此比例下两端不可分辨，以单一位置线表示；不放大端点距离。")
        else:
            marks.append(f'<span class="band" style="left:{x:.12g}%;width:{width:.12g}%"></span>')
            note = "实框斜纹表示用户假设区间。"
    if row["crr_critical_in_declared_range"]:
        # Display geometry only; the exact analysis flags govern every conclusion.
        x = 100 * (row["crr_critical"] - float(lo)) / float(hi - lo)
        marks.append(f'<span class="critical-mark" style="left:{x:.12g}%"></span>')
        note += " 虚线为域内临界位置（近似显示）。"
    else:
        note += " 域外交点不绘入横轴，也不夹到端点。"
    return ('<div class="axis" role="img" aria-label="声明域上的假设区间与临界位置，精确关系见文字">'
            + "".join(marks) + '</div><div class="axis-ends">'
            f'<span class="num">{_text(domain["min"])}</span>'
            f'<span class="num">{_text(domain["max"])}</span></div>'
            f'<p class="legend">{note}</p>')


def _endpoint(endpoint: dict, literal: str, label: str) -> str:
    values = (("减重节省", "saving_mass_W"), ("降风阻节省", "saving_drag_W"),
              ("降风阻 − 减重", "drag_minus_mass_W"))
    powers = "".join(f'<div><dt>{name}</dt><dd class="num">{_power(endpoint[key])}</dd></div>'
                     for name, key in values)
    return (f'<div class="endpoint"><h4>{label} · Crr（1）</h4>'
            f'<code class="bound">{_text(literal)}</code><dl class="powers">{powers}</dl>'
            f'<p class="status">{_CHOICE[endpoint["preferred"]]}</p></div>')


def _speed(row: dict, result: dict) -> str:
    title, explanation = _RELATION[row["interval_relation"]]
    critical = _text(row["crr_critical_text"])
    if row["out_of_domain_math"]:
        location = '<strong class="outside">域外数学交点 · 不可写入研究配置</strong>'
    else:
        location = "临界值在声明域内"
    stable = row["stable_choice_in_interval"]
    if stable is not None:
        explanation += " 精确判定：" + _CHOICE[stable] + "。"
    interval = result["crr_interval"]
    endpoints = ""
    if interval is not None:
        ends = row["endpoint_deltas_W"]
        endpoints = ('<div class="endpoints">'
                     + _endpoint(ends["at_crr_min"], interval["min_text"], "下端点")
                     + _endpoint(ends["at_crr_max"], interval["max_text"], "上端点") + '</div>')
    return (f'<article class="speed"><div class="speed-head"><h3>{_speed_label(row["speed_label"])}'
            f' · {_text(row["speed_mps"])} m/s</h3><span class="status">{title}</span></div>'
            f'<p>{explanation}</p><p class="critical">Crr* ≈ <code>{critical}</code>（1）<br>{location}</p>'
            + _axis(row, result)
            + '<div class="directions"><div>Crr &lt; Crr*<span>降风阻方案更优</span></div>'
            '<div>Crr = Crr*<span>两方案真并列</span></div>'
            '<div>Crr &gt; Crr*<span>减重方案更优</span></div></div>' + endpoints + '</article>')


def render_html(result: dict, *, candidate_bound_text: str | None = None) -> str:
    """Render one successful analyze result without loading input or reclassifying it."""
    if result.get("schema") == "rd72-candidate-crr-sensitivity-1":
        return _candidate_html(result, candidate_bound_text)
    if result["command_status"] != "ok":
        raise ValueError("a successful interval snapshot is required")
    interval = result["crr_interval"]
    priorities = result["remeasure_priority_speeds"]
    if interval is None:
        decision = "区间未知，补测优先级未确定"
        reason = "先给出有依据的滚阻假设区间，再检查哪种速度可能发生选型反转。当前没有滚阻测量值。"
        hypothesis = "未给出滚阻假设区间。"
    else:
        decision = ("优先补测：" + "、".join(map(_speed_label, priorities)) if priorities else
                    "当前假设区间未触发优先补测")
        reason = ("这些速度的区间跨过临界值，滚阻实测结果可能改变减重与降风阻的选择。" if priorities else
                  "仅跨越临界值才触发补测优先级；端点触碰与真并列分别说明。此结论不代表无需任何测量。")
        hypothesis = (f'用户假设闭区间：<code>[{_text(interval["min_text"])}, '
                      f'{_text(interval["max_text"])}]</code>（无量纲 1）。')
    rows = "".join(_speed(row, result) for row in result["speeds"])
    constants = result["constants"]
    formulae = "".join(f'<dt>{_text(key)}</dt><dd><code>{_text(value)}</code></dd>'
                       for key, value in constants["formula"].items())
    identity = "".join(f'<dt>{label}</dt><dd><code>{_text(result[key])}</code></dd>' for label, key in (
        ("研究 ID", "study_id"), ("研究内容身份", "study_identity"), ("输入文件名", "input"),
        ("结果 schema", "schema"), ("科学状态", "scientific_validation")))
    return ('<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            f'<title>滚阻区间 · 选型与补测决策</title><style>{_CSS}</style></head><body>'
            '<a class="skip" href="#main">跳至决策内容</a><header>'
            '<div class="eyebrow">RD72 / 公开假设输入 / 离线解析报告</div>'
            '<h1>滚阻不确定时，<br>哪种设计值得优先选择？</h1>'
            '<p>单独减重 50 kg 与单独降低 CdA 0.03 m²，相对同一基准比较初始阻力功率节省。'
            '先看会反转的速度，再决定在哪里补测滚阻。</p>'
            '<div class="notice"><strong>未校准研究原型 · assumed / analytical / unvalidated</strong>'
            '<p><strong>共同假定限制：</strong>本页两方案共用同一个 Crr，不能推断载荷改变后各自偏移仍稳定。'
            '如需比较两种载荷各自偏移，改用 <code>--candidate-crr-bound B</code>；与原上下限互斥。</p>'
            '<p>假设区间不是概率分布、测量误差或已标定范围。没有新增实测、原生运行或重放，'
            '不能据此推断油耗、续航、累计能量或实车精度。</p></div>'
            '<nav aria-label="报告章节"><a href="#decision">补测决策</a>'
            '<a href="#comparison">区间与端点</a><a href="#sources">来源与边界</a></nav></header>'
            '<main id="main"><section id="decision" class="decision">'
            f'<h2>01 / 测量决策</h2><strong>{decision}</strong><p>{reason}</p><p>{hypothesis}</p></section>'
            '<section id="comparison"><h2>02 / 选型在哪些位置改变</h2>'
            '<p class="muted">km/h 为工况的名义车速标签；计算沿用标题所列 pilot 原始 SI 车速，不按名义值取整。</p>'
            '<p>两种速度共用声明域横轴：Crr 从 0 到 0.02（1），来自 baseline.rolling-coefficient.range。'
            '横轴只表达位置，精确关系与选择见文字；域外临界值不在图内。</p>'
            + rows + '<p class="muted">端点功率单位为 W，数值以 8 位有效数字近似展示；'
            '原始十进制端点完整保留。差值为降风阻节省减去减重节省，正值偏向降风阻，负值偏向减重。'
            '显示舍入相同不代表真并列，排序与补测均沿用精确有理数判定。</p></section>'
            '<section id="sources"><h2>03 / 来源、公式与适用边界</h2>'
            f'<dl class="identity">{identity}<dt>案例数</dt><dd>{_text(result["case_count"])}</dd></dl>'
            '<p>参数来源为公开 pilot 的 assumed 输入。正车速采用 pilot JSON 浮点字面量；'
            '报告复用本次唯一分析结果，不把显示的 Crr* 反算为真值。</p>'
            f'<p>标准重力 g = {_text(constants["g_m_s2"])} m/s²；空气密度 ρ = '
            f'{_text(constants["rho_kg_m3"])} kg/m³，来自 pilot baseline.air-density-kg-m3。'
            'Δm = 50 kg；ΔCdA = 0.03 m²。</p>'
            f'<dl class="identity formula">{formulae}</dl>'
            '<p>仅适用初始平路、静风（无风）、正车速、无驱动制动、常滚阻及固定质量差与 CdA 差的解析功率对照。没有真实车辆参考数据授权，未经验证。'
            '两项改造分别比较，不能直接相加为联合方案。声明域是输入约束，'
            '域内不代表车辆或制造可行性；域外仅为数学交点，不可写入研究配置。</p></section></main>'
            '<footer>可离线保存和打印 · 无外部资源与脚本<br>'
            '命令成功只表示分析完成，科学状态保持 unvalidated；独立复核另行记录。</footer></body></html>\n')

_CANDIDATE_CSS = """
body.candidate { font-size:15px; line-height:1.6; }
.candidate header,.candidate main,.candidate footer { max-width:68rem; padding:1.2rem clamp(1rem,4vw,2.5rem); }
.candidate header { padding-top:2rem; padding-bottom:0; }
.candidate h1 { font-size:clamp(1.6rem,4vw,2.3rem); margin:.5rem 0; }
.candidate h2 { font-size:1.2rem; margin:0 0 .6rem; }
.candidate p { margin:.4rem 0 .7rem; }
.candidate .notice { margin:1rem 0; padding:.8rem 1rem; }
.candidate section { margin-bottom:1.6rem; }
.candidate .decision strong { font-size:1.1rem; }
.risk-row { border-top:1px solid var(--rule); padding:1rem 0; break-inside:avoid; }
.risk-head { display:flex; flex-wrap:wrap; align-items:baseline; justify-content:space-between; gap:.25rem 1rem; }
.risk-head h3 { font-size:1rem; }
.risk-state { font-weight:650; }
.risk-state[data-relation="crosses"],.risk-state[data-relation="touches boundary"] { color:var(--warn); }
.gap-axis { position:relative; height:1.5rem; margin:.7rem .25rem .2rem; border-bottom:1px solid var(--rule); }
.gap-zero { position:absolute; left:50%; top:0; bottom:-.2rem; border-left:2px dashed var(--ink); }
.gap-band { position:absolute; top:.4rem; height:.65rem; border:1px solid var(--accent); background:#c5ded6; }
.gap-nominal { position:absolute; top:.1rem; bottom:-.2rem; border-left:3px solid var(--ink); }
.gap-scale { display:grid; grid-template-columns:1fr 1fr 1fr; font-size:.85rem; margin:0 .25rem; }
.gap-scale span:nth-child(2) { text-align:center; }
.gap-scale span:last-child { text-align:right; }
.gap-values { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.5rem 1.25rem; margin-top:.5rem; }
.gap-values dt { font-size:.85rem; }
.gap-values dd { font-size:1rem; }
.candidate details { border-top:1px solid var(--rule); padding:.7rem 0; }
.candidate summary { cursor:pointer; font-weight:600; padding:.25rem 0; }
.crossings { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.75rem 2rem; }
.crossings > div { min-width:0; }
.crossings dd { overflow-wrap:anywhere; }
.case-ids { font-size:.85rem; overflow-wrap:anywhere; }
.candidate ol { padding-left:1.4rem; }
@media(max-width:40rem) {
  .gap-values,.crossings { grid-template-columns:1fr; gap:.3rem; }
  .gap-values > div { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.3fr); gap:.5rem; }
  .gap-values dd { text-align:right; }
  .risk-head { display:block; }
}
@media print {
  .candidate header,.candidate main,.candidate footer { max-width:none; padding:.5rem 0; }
  body.candidate { font-size:9pt; }
  .candidate h1 { font-size:19pt; }
  .candidate section { margin-bottom:1rem; }
  .risk-row { padding:.55rem 0; }
  .candidate details { break-inside:avoid; }
  .candidate details::details-content { content-visibility:visible; display:block; }
  .gap-band { print-color-adjust:exact; }
}
"""

_CANDIDATE_RELATION = {
    "strictly one side": "确定 · 区间内保持名义领先",
    "touches boundary": "触边 · 最坏端点恰好持平",
    "crosses": "可能反转 · 区间跨零",
    "only tie": "真并列 · 区间仅含零",
}
_RANGE_TEXT = {
    "inside_declared_range": "声明域内",
    "on_declared_boundary": "恰在声明域边界",
    "below_declared_range": "低于声明域（域外数学交点）",
    "above_declared_range": "高于声明域（域外数学交点）",
}


def _number(value: float, *, signed: bool = False) -> str:
    return _text(format(value, "+.12g" if signed else ".12g"))


def _candidate_label(row: dict) -> str:
    label = _speed_label(row["scenario_id"].split("_")[0])
    return f'{label} · 名义 Crr {_number(row["nominal_crr"])}'


def _gap_row(row: dict, extent: float) -> str:
    # Geometry describes already classified output. No clipping, minimum width,
    # epsilon, or display rounding determines a winner or a tie.
    left = 50 + 50 * row["min_gap_W"] / extent
    width = 50 * (row["max_gap_W"] - row["min_gap_W"]) / extent
    nominal = 50 + 50 * row["nominal_gap_W"] / extent
    state = _CANDIDATE_RELATION[row["relation"]]
    values = "".join(
        f'<div><dt>{label}</dt><dd class="num">{_number(row[key], signed=True)} W</dd></div>'
        for label, key in (("名义 D", "nominal_gap_W"), ("最小 D", "min_gap_W"), ("最大 D", "max_gap_W"))
    )
    return (f'<article class="risk-row"><div class="risk-head"><h3>{_candidate_label(row)}</h3>'
            f'<span class="risk-state" data-relation="{_text(row["relation"])}">{state}</span></div>'
            f'<p>名义领先：<strong>{_CHOICE[row["nominal_preferred"]]}</strong></p>'
            '<div class="gap-axis" role="img" aria-label="功率差区间与名义位置；精确关系见本工况文字与数值">'
            '<span class="gap-zero"></span>'
            f'<span class="gap-band" style="left:{left:.12g}%;width:{width:.12g}%"></span>'
            f'<span class="gap-nominal" style="left:{nominal:.12g}%"></span></div>'
            f'<div class="gap-scale"><span>−{_number(extent)} W</span><span>0 W</span>'
            f'<span>+{_number(extent)} W</span></div><dl class="gap-values">{values}</dl></article>')


def _candidate_details(row: dict) -> str:
    crossings = "".join(
        f'<div><dt>{label}</dt><dd class="num">{_number(row[key + "_crr"])}（1）</dd>'
        f'<dd>{_RANGE_TEXT[row[key + "_range_relation"]]}</dd></div>'
        for label, key in (("只改变减重方案 Crr，另一侧固定", "lighter_only_tie"),
                           ("只改变降风阻方案 Crr，另一侧固定", "lower_drag_only_tie"),
                           ("两侧共用 Crr 的持平交点", "common_tie"))
    )
    in_range = "声明域内可达" if row["independent_tie_in_range"] else "声明域内不可达"
    return (f'<details><summary>{_candidate_label(row)} · 交点与案例</summary>'
            f'<p>初始 SI 车速 {_number(row["speed_m_s"])} m/s；两侧各自 Crr 范围 '
            f'[{_number(row["perturbed_crr_min"])}, {_number(row["perturbed_crr_max"])}]（1）。</p>'
            f'<dl class="crossings">{crossings}<div><dt>独立反向偏移首次可持平的每侧界 B*</dt>'
            f'<dd class="num">{_number(row["independent_tie_bound"])}（1）</dd><dd>{in_range}</dd></div></dl>'
            f'<p>施于减重方案的额外正阻力持平值：<span class="num">'
            f'{_number(row["tie_extra_lighter_N"], signed=True)} N</span>。'
            '正号使减重方案更吃亏，负号表示需减少其阻力；这是反对行进方向的阻力大小，'
            '不是车体 +X 的力分量。</p>'
            f'<p>减重：{_number(row["lighter_mass_kg"])} kg / {_number(row["lighter_cda_m2"])} m²；'
            f'降风阻：{_number(row["lower_drag_mass_kg"])} kg / {_number(row["lower_drag_cda_m2"])} m²。</p>'
            f'<p class="case-ids">工况 <code>{_text(row["scenario_id"])}</code><br>'
            f'减重 case <code>{_text(row["case_ids"]["lighter"])}</code><br>'
            f'降风阻 case <code>{_text(row["case_ids"]["lower_drag"])}</code></p></details>')


def _candidate_html(result: dict, bound_text: str | None) -> str:
    rows = result["scenarios"]
    extent = max(abs(row[key]) for row in rows for key in ("min_gap_W", "max_gap_W"))
    # The frozen pilot always has nonzero gaps; scale is presentation only.
    extent *= 1.08
    priorities = sorted(rows, key=lambda row: row["independent_tie_bound"])
    counts = {relation: sum(row["relation"] == relation for row in rows) for relation in _CANDIDATE_RELATION}
    light_mass = _number(rows[0]["lighter_mass_kg"])
    drag_mass = _number(rows[0]["lower_drag_mass_kg"])
    literal = _text(bound_text) if bound_text is not None else _number(result["bound"])
    summary = (f'{counts["crosses"]} 个工况可能反转 · {counts["touches boundary"]} 个触边 · '
               f'{counts["strictly one side"]} 个保持领先 · {counts["only tie"]} 个真并列')
    priority_list = "".join(
        f'<li>{_candidate_label(row)}：每侧界 B* ≈ <span class="num">'
        f'{_number(row["independent_tie_bound"])}</span>（1）；{_CANDIDATE_RELATION[row["relation"]]}。</li>'
        for row in priorities
    )
    identity = "".join(f'<dt>{label}</dt><dd><code>{_text(result[key])}</code></dd>' for label, key in (
        ("研究 ID", "study_id"), ("研究内容身份", "study_identity"), ("结果 schema", "schema"),
        ("原生调用次数", "invocations_started"), ("实测结果", "results"), ("科学状态", "scientific_validation")))
    formulae = "".join(f'<dt>{_text(key)}</dt><dd><code>{_text(value)}</code></dd>'
                       for key, value in result["formulae"].items())
    return ('<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            f'<title>两种载荷各自滚阻偏差 · 选型风险</title><style>{_CSS}{_CANDIDATE_CSS}</style></head>'
            '<body class="candidate"><a class="skip" href="#main">跳至决策内容</a><header>'
            '<div class="eyebrow">RD72 / 初始阻力功率 / 离线解析报告</div>'
            '<h1>各自滚阻偏移后，领先还稳吗？</h1>'
            f'<p>减重方案车重 {light_mass} kg，降风阻方案车重 {drag_mass} kg（质量来自 pilot 输入）。'
            f'两方案的 Crr 各自可相对名义值偏移 ±<code>{literal}</code>（无量纲 1），允许独立变化。</p>'
            '<div class="notice"><strong>假设分析 · assumed / analytical / unvalidated</strong>'
            '<p>静风平路、初始车速、无驱动制动；固定质量、CdA 与空气密度。'
            '偏差界是用户假设，不是测量误差、分布或已标定范围。无真实车辆参考数据授权，未经验证。</p></div>'
            '<nav aria-label="报告章节"><a href="#decision">选型风险</a><a href="#next">下一步补测</a>'
            '<a href="#details">交点与来源</a></nav></header><main id="main">'
            '<section id="decision" class="decision"><h2>01 / 四工况选型风险</h2>'
            f'<strong>{summary}</strong>'
            '<p>D = P_lighter − P_lower_drag（W）：<strong>正号 → 降风阻更省；负号 → 减重更省</strong>。'
            '色带为给定各自 ±B 下的最小至最大差，实线为名义 D，虚线为零。四图同一范围、同一零线。</p>'
            + "".join(_gap_row(row, extent) for row in rows)
            + '<p class="legend">窄差可能小于一个像素，仍保留有符号数值与内核精确分类，不能视作平局。'
            '数值以 12 位有效数字近似显示；B 的命令行原文字面量完整保留。触边包含持平，尚不反转。</p></section>'
            '<section id="next"><h2>02 / 下一步：先测两种实际载荷</h2>'
            '<p><strong>优先测 60 km/h 的 1550 kg / 1600 kg 载荷对，再补 100 km/h。</strong>'
            '同轮胎、胎压、温度条件下分别测滚阻力或 Crr，同时记录前后轴/轮胎载荷分配；'
            '只测原车单值不足以验证共同 Crr 假定。</p>'
            '<p>以下按最先可持平的每侧界从小到大列出脆弱性；rr10/rr12 是假设标签，并非两次实测。'
            '当前界内保持领先也不等于无需测量，B* 不是测量精度要求。</p>'
            f'<ol>{priority_list}</ol></section>'
            '<section id="details"><h2>03 / 交点、案例与适用边界</h2>'
            '<p><strong>100 km/h 的共用 Crr 交点域外，不代表独立偏移永远不会反转。</strong>'
            '单侧变化与共用变化是独立盒的不同截面；各交点及域内性由解析内核给出。'
            '声明域为 Crr ∈ [0, 0.02]，域内不代表制造可行性，域外交点不可写回研究配置。</p>'
            + "".join(_candidate_details(row) for row in rows)
            + '<details><summary>研究身份、公式与来源</summary>'
            f'<dl class="identity">{identity}</dl><dl class="identity formula">{formulae}</dl>'
            f'<p>标准重力 g = {_number(result["constants"]["gravity_mps2"])} m/s²；'
            f'空气密度 ρ = {_number(result["constants"]["air_density_kg_m3"])} kg/m³。'
            '参数来自同一公开 pilot 的 assumed 输入，初始 SI 车速沿用 pilot 原字面量；'
            '60/100 km/h 为名义标签，不按名义值取整。报告只消费本次内核快照，不重新分析输入。</p></details>'
            '<p>没有新实测、原生运行或重放。缺失轮胎载荷/速度曲线、温压历史及气动改装变化，'
            '不能据此推断油耗、续航、累计能量或实车精度。命令参数 '
            '<code>--candidate-crr-bound B</code> 与 <code>--crr-min/--crr-max</code> 互斥；'
            '原参数描述两方案共用一个 Crr 的假设。</p></section></main>'
            '<footer>未校准研究原型 · 可离线保存和打印 · 无外部资源与脚本<br>'
            '命令成功仅表示分析完成，科学状态保持 unvalidated。</footer></body></html>\n')
