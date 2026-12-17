"""Static Chinese review of the existing successful proposal; no I/O or planning."""

from __future__ import annotations

from decimal import Decimal, localcontext
from html import escape


_CSS = """
:root { color-scheme:light; --ink:#172431; --muted:#495969; --rule:#a1adba;
  --accent:#005b53; --wash:#e8f1ef; --caution:#754100; --paper:#fff; }
* { box-sizing:border-box; min-width:0; }
body { margin:0; color:var(--ink); background:var(--paper);
  font:16px/1.65 'Segoe UI','Microsoft YaHei UI','PingFang SC',system-ui,sans-serif;
  overflow-wrap:anywhere; }
header, main, footer { max-width:76rem; margin:auto; padding:2rem clamp(1rem,4vw,3rem); }
header { padding-top:3rem; padding-bottom:1rem; }
main { padding-top:0; }
h1 { font-size:clamp(1.8rem,4vw,2.7rem); line-height:1.3; margin:.6rem 0 1rem; }
h2 { font-size:1.45rem; line-height:1.4; margin:2.5rem 0 1rem; }
h3 { font-size:1.1rem; margin:0; }
p { margin:.6rem 0 1rem; }
.eyebrow, .note, dt { color:var(--muted); }
.eyebrow, .note { font-size:.875rem; }
.eyebrow { letter-spacing:.04em; }
.notice { background:var(--wash); padding:1rem 1.25rem; margin:1.5rem 0; }
.notice p:last-child { margin-bottom:0; }
.status { color:var(--caution); }
a { color:var(--accent); text-underline-offset:.2em; }
nav { display:flex; flex-wrap:wrap; gap:.5rem 1.5rem; }
nav a, summary { min-height:44px; padding:.5rem 0; }
nav a { display:inline-flex; align-items:center; }
:focus-visible { outline:3px solid #9c4600; outline-offset:3px; }
.skip { position:absolute; top:-10rem; left:1rem; background:var(--paper); padding:.7rem; }
.skip:focus { top:1rem; }
.values, .budget { display:grid; grid-template-columns:repeat(3,minmax(0,1fr));
  margin:1rem 0; border-top:2px solid var(--ink); border-bottom:1px solid var(--rule); }
.values > div, .budget > div { padding:1rem 1rem 1rem 0; }
dt { font-size:.875rem; }
dd { margin:.35rem 0 0; }
.num, code { font-family:Consolas,ui-monospace,monospace; font-variant-numeric:tabular-nums;
  overflow-wrap:anywhere; white-space:normal; }
.digits, .unit { display:inline-block; max-width:100%; }
h1 .num { font-size:clamp(1.125rem,2.8vw,2rem); }
.values dd { font-size:clamp(1rem,2.5vw,1.9rem); line-height:1.5; }
.target { color:var(--accent); font-weight:600; }
.changes { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1.5rem; }
.change { border-left:3px solid var(--rule); padding:.2rem 1rem; }
.change p { margin:.5rem 0 0; }
.change .num { font-size:1.2rem; }
.case { border-top:1px solid var(--rule); padding:1.25rem 0; }
.case-head { display:flex; flex-wrap:wrap; gap:.4rem 1rem; align-items:baseline; }
.case-head .note { margin:0; }
.case-values { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:1rem; margin:.75rem 0; }
details { margin-top:.75rem; }
summary { cursor:pointer; color:var(--accent); font-weight:600; }
.identity { margin:.75rem 0; }
.identity dd { margin:0 0 .85rem; }
code { font-size:.875rem; }
footer { border-top:2px solid var(--ink); font-size:.875rem; }
@media (max-width:40rem) {
  header { padding-top:1.5rem; }
  .values, .budget, .changes, .case-values { grid-template-columns:1fr; }
  .values > div, .budget > div { padding:.75rem 0; }
  .values > div + div, .budget > div + div { border-top:1px solid var(--rule); }
  .case-values { gap:.5rem; }
  .case-values > div { display:grid; grid-template-columns:5rem minmax(0,1fr); gap:.5rem; }
  .case-values dd { margin:0; }
}
@media print {
  @page { margin:15mm; }
  body { font-size:10pt; }
  header, main, footer { max-width:none; padding:.5rem 0; }
  nav, .skip { display:none; }
  details > * { display:block !important; }
  details::details-content { content-visibility:visible; }
  summary { list-style:none; }
  .notice { background:transparent; border:1px solid var(--rule); }
  h2, h3, summary { break-after:avoid; }
  .case, .change, .identity { break-inside:avoid; }
}
"""


def _text(value) -> str:
    return escape(str(value), quote=True)


def _number(value) -> str:
    # Keep every decimal digit of the stored number, including adjacent legal targets.
    text = format(Decimal(str(value)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _quantity(value, unit) -> str:
    return (f'<span class="num"><span class="digits">{_text(_number(value))}</span> '
            f'<span class="unit">{_text(unit)}</span></span>')


def _identity(items) -> str:
    return '<dl class="identity">' + "".join(
        f'<dt>{_text(label)}</dt><dd><code>{_text(value)}</code></dd>' for label, value in items
    ) + '</dl>'


def _case(row, index, unit) -> str:
    return (f'<article class="case" data-scenario="{_text(row["scenario_id"])}">'
            f'<div class="case-head"><h3>{index:02d} / 工况 <code>{_text(row["scenario_id"])}</code></h3>'
            f'<p class="note">候选 <code>{_text(row["candidate_id"])}</code></p></div>'
            '<dl class="case-values"><div><dt>唯一选项</dt>'
            f'<dd><code>{_text(row["option"])}</code></dd></div><div><dt>修改前</dt>'
            f'<dd>{_quantity(row["before"], unit)}</dd></div><div><dt>拟议修改后</dt>'
            f'<dd>{_quantity(row["after"], unit)}</dd></div></dl>'
            '<details><summary>核对完整旧、新案例 ID</summary>'
            + _identity((("旧 case ID", row["before_case_id"]), ("新 case ID", row["after_case_id"])))
            + '</details></article>')


def render_html(proposal: dict) -> str:
    """Render the successful in-memory snapshot once; all source text is escaped."""
    if proposal["command_status"] != "ok":
        raise ValueError("a successful proposal snapshot is required")
    p = proposal["parameter"]
    label = "质量" if p["name"] == "mass-kg" else "阻力面积 CdA"
    unit = "m²" if p["unit"] == "m^2" else p["unit"]
    baseline, previous, target = (Decimal(str(p[key])) for key in ("baseline", "previous_override", "absolute_target"))
    # Decimal differences are presentation of stored inputs, never solver-derived quantities.
    with localcontext() as context:
        context.prec = 400
        base_change, prior_change = baseline - target, target - previous
    direction = "再减少" if target < previous else "回调增加"
    title = f'将 {p["candidate_id"]} 的{label}调整至 {_number(target)} {unit}'
    values = "".join(f'<div><dt>{name}</dt><dd{style}>{_quantity(value, unit)}</dd></div>'
                     for name, value, style in (("原基准", baseline, ""), ("原候选", previous, ""),
                                                ("拟议绝对目标", target, ' class="target"')))
    budget = "".join(f'<div><dt>{name}</dt><dd class="num">{_text(proposal[key])}</dd></div>' for name, key in (
        ("受影响案例", "affected_case_count"), ("未改变案例", "unchanged_case_count"),
        ("预计记录行数", "estimated_rows"), ("预计运行次数", "estimated_runs"),
        ("预计重放次数", "estimated_replays"), ("预计调用合计", "estimated_invocations")))
    cases = "".join(_case(row, index, unit) for index, row in enumerate(proposal["affected_cases"], 1))
    identities = _identity((("原研究 ID", proposal["original"]["study_id"]),
                            ("建议研究 ID（尚未写入定义）", proposal["proposal_study_id"]),
                            ("原研究内容身份 SHA-256", proposal["original"]["study_identity"]),
                            ("拟议研究内容身份 SHA-256", proposal["study_identity"]),
                            ("原输入字节 SHA-256", proposal["original"]["source_sha256"])))
    return ('<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            f'<title>{_text(title)} · 只读提案</title><style>{_CSS}</style></head><body>'
            '<a class="skip" href="#main">跳至修改内容</a><header>'
            '<div class="eyebrow">RD72 / 设计修改审阅 / 只读提案</div>'
            f'<h1>将 {_text(p["candidate_id"])} 的{label}调整至 {_quantity(target, unit)}</h1>'
            '<p>检查绝对目标、两种比较基点与四个变化案例，再决定是否申请新的计算授权。</p>'
            '<div class="notice"><strong>只读提案 · 不会写回 pilot</strong>'
            f'<p>来源 <code>{_text(p["source"])}</code> · 校准状态 <code>{_text(p["calibration_status"])}</code> · '
            f'科学状态 <code>{_text(proposal["scientific_validation"])}</code></p>'
            '<p class="status">未授权 · 结果未知（unknown）</p></div>'
            '<nav aria-label="报告章节"><a href="#change">核对目标</a><a href="#cases">检查四个案例</a>'
            '<a href="#authorization">查看授权与计划</a></nav></header><main id="main">'
            '<section id="change"><h2>01 / 核对这次改动</h2>'
            f'<dl class="values">{values}</dl><div class="changes">'
            '<div class="change"><h3>从原基准到目标</h3>'
            f'<p>减少 {_quantity(base_change, unit)}</p>'
            '<p class="note">原基准 − 拟议绝对目标</p></div>'
            '<div class="change"><h3>从原候选到目标</h3>'
            f'<p>{direction} {_quantity(abs(prior_change), unit)}</p>'
            f'<p class="note">{"目标比原候选更接近基准。" if prior_change > 0 else "目标比原候选进一步降低。"}'
            '</p></div></div><p class="note">数值保留提案对象中的十进制有效数字；变化只表示输入参数差，'
            '不代表性能或能量结果。两种比较基点分别列出。</p></section>'
            '<section id="cases"><h2>02 / 检查四个受影响案例</h2>'
            '<p>每个案例只改变下列一个选项；完整旧、新 ID 可展开核对，打印时一并显示。'
            '旧版浏览器如仍隐藏详情，请在打印前手动展开。</p>'
            f'{cases}</section><section id="authorization"><h2>03 / 查看计划，另行申请授权</h2>'
            f'<dl class="budget">{budget}</dl>'
            f'<p>已启动 <span class="num">{_text(proposal["invocations_started"])}</span> 次调用；'
            f'本次新启动 <span class="num">{_text(proposal["newly_started"])}</span>；'
            f'历史剩余 <span class="num">{_text(proposal["old_batch_remainder"])}</span>。</p>'
            '<p class="status">后续运行与重放未授权，pilot 写回未获批准，结果未知。'
            '以上次数仅为计划，不构成执行授权。</p>'
            '<p>执行前需由所有者另行批准新预算、冻结拟议输入，并在新独占目录安排运行与重放。'
            '本页不会启动计算；未提供性能排序、能量结果或科学验收结论。</p>'
            f'<details><summary>核对研究身份与输入字节摘要</summary>{identities}</details>'
            '</section></main><footer>未校准研究原型 · assumed / unvalidated。'
            '本页仅呈现同一份已校验提案，可离线阅读与打印。</footer></body></html>\n')
