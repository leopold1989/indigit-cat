"""Pure presentation of one checked screen snapshot; no I/O or road-load math."""

from __future__ import annotations

from html import escape


_CHOICE = {"lighter": "减重方案", "lower_drag": "降风阻方案", "tie": "两方案并列"}
_CSS = """
:root { color-scheme:light; --ink:#1d1d1f; --muted:#54545a; --line:#d2d2d7;
  --accent:#00665e; --wash:#f5f5f7; --warn:#854300; }
* { box-sizing:border-box; min-width:0; }
html { scroll-padding-top:1rem; }
body { margin:0; background:#fff; color:var(--ink); font:16px/1.6
  'Segoe UI','Microsoft YaHei UI','PingFang SC',system-ui,sans-serif; overflow-wrap:anywhere; }
header,main,footer { max-width:72rem; margin:auto; padding:0 clamp(1rem,4vw,3rem); }
header { padding-top:2.8rem; }
h1 { font-size:clamp(1.65rem,3.5vw,2.5rem); line-height:1.25; letter-spacing:-.03em; margin:.5rem 0; }
h2 { font-size:1.25rem; line-height:1.4; margin:0 0 .5rem; }
p { margin:.5rem 0 1rem; }
.eyebrow,.note,dt { color:var(--muted); font-size:.875rem; }
.eyebrow { letter-spacing:.08em; }
.target { font-size:clamp(1.55rem,4.1vw,3rem); line-height:1.4; margin:.75rem 0; letter-spacing:-.035em; }
.target .new { color:var(--accent); }
.num,code { font-family:Consolas,ui-monospace,monospace; font-variant-numeric:tabular-nums; letter-spacing:0; }
.summary { border-left:3px solid var(--accent); padding-left:1rem; margin:1rem 0; }
.summary p { margin:.3rem 0; }
.caution { color:var(--warn); }
nav { display:flex; flex-wrap:wrap; gap:.5rem 1.5rem; border-bottom:1px solid var(--line); }
a { color:var(--accent); text-underline-offset:.2em; }
nav a,summary { min-height:44px; padding:.65rem 0; }
.skip { position:absolute; top:-10rem; left:1rem; background:#fff; padding:.7rem; }
.skip:focus { top:1rem; }
:focus-visible { outline:3px solid var(--warn); outline-offset:3px; }
section { padding:1.7rem 0; }
.chart { margin-top:1rem; }
.axis,.row { display:grid; grid-template-columns:10rem minmax(0,1fr) 14rem; gap:1rem; }
.ticks { display:flex; justify-content:space-between; font-size:.8rem; color:var(--muted); }
.row { padding:.95rem 0; border-bottom:1px solid var(--line); align-items:center; }
.row.group { border-top:1px solid var(--ink); }
.condition strong,.decision strong { display:block; }
.condition small,.decision small { display:block; font-size:.8rem; color:var(--muted); }
.plot { position:relative; align-self:stretch; display:flex; align-items:center; min-height:4rem; }
.plot::before { content:''; position:absolute; top:0; bottom:0; left:50%; border-left:1px solid var(--ink); }
.plot::after { content:''; position:absolute; left:0; right:0; top:50%; border-top:1px solid var(--line); z-index:-1; }
.bar { position:absolute; height:.55rem; background:var(--accent); }
.bar.negative { background:var(--muted); }
.margin { position:relative; width:100%; text-align:center; padding-bottom:2.2rem; font-size:.875rem; }
.reversal { font-weight:600; }
details { margin:.5rem 0; border-bottom:1px solid var(--line); }
summary { cursor:pointer; color:var(--accent); }
.metrics { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:1rem; margin:.5rem 0 1rem; }
dd { margin:.25rem 0 1rem; }
.identity dd,code { overflow-wrap:anywhere; }
.cases dl { margin-bottom:1.5rem; }
.boundary { background:var(--wash); padding:1rem 1.25rem; }
footer { color:var(--muted); border-top:1px solid var(--line); padding-top:1rem; padding-bottom:2rem; font-size:.85rem; }
@media(max-width:45rem) {
  header { padding-top:1.5rem; }
  .axis,.row { grid-template-columns:6.5rem minmax(0,1fr); gap:.5rem; }
  .axis > :last-child { display:none; }
  .decision { grid-column:1 / -1; display:flex; flex-wrap:wrap; gap:.25rem 1rem; }
  .decision small { align-self:center; }
  .metrics { grid-template-columns:repeat(2,minmax(0,1fr)); gap:.25rem 1rem; }
  .margin { font-size:.8rem; }
}
@media print {
  @page { margin:14mm; }
  body { font-size:10pt; }
  header,main,footer { max-width:none; padding:0; }
  nav,.skip { display:none; }
  section { padding:1rem 0; }
  details > * { display:block !important; }
  details::details-content { content-visibility:visible; }
  summary { list-style:none; }
  .row,.metrics { break-inside:avoid; }
  h2,summary { break-after:avoid; }
  .bar { print-color-adjust:exact; }
}
"""


def _text(value) -> str:
    return escape(str(value), quote=True)


def _number(value) -> str:
    text = str(value)
    return text[:-2] if text.endswith(".0") else text


def _power(value) -> str:
    # Tiny nonzero values keep their sign; never turn a displayed near-tie into zero.
    return (f"{value:+.8g}" if 0 < abs(value) < .001 else f"{value:+.3f}") + " W"


def _condition(row) -> str:
    return f'{row["speed_m_s"] * 3.6:.0f} km/h · Crr {_number(row["crr"])}'


def _identities(items) -> str:
    return '<dl class="identity">' + ''.join(
        f'<dt>{_text(label)}</dt><dd><code>{_text(value)}</code></dd>' for label, value in items
    ) + '</dl>'


def _row(row, extent, group) -> str:
    margin = row["margin_after_W"]
    width = abs(margin) / extent * 50
    left = 50 if margin >= 0 else 50 - width
    direction = "新候选节省更多" if margin > 0 else "固定对照节省更多" if margin < 0 else "节省差值为零"
    changed = "选择反转" if row["preference_changed"] else "选择未变"
    winner = "两方案并列" if row["preferred_after"] == "tie" else _CHOICE[row["preferred_after"]] + "占优"
    increment = "增加" if row["change_in_saving_W"] > 0 else "减少" if row["change_in_saving_W"] < 0 else "不变"
    return (f'<div class="row{" group" if group else ""}" data-scenario="{_text(row["scenario_id"])}">'
            f'<div class="condition"><strong>{row["speed_m_s"] * 3.6:.0f} km/h</strong>'
            f'<small>Crr {_text(_number(row["crr"]))}（1）</small></div>'
            f'<div class="plot"><div class="bar{" negative" if margin < 0 else ""}" aria-hidden="true" '
            f'style="left:{left:.15g}%;width:{width:.15g}%"></div>'
            f'<div class="margin num" title="{_text(margin)} W">{_text(_power(margin))}</div></div>'
            f'<div class="decision"><strong>{winner}</strong>'
            f'<small class="{"reversal" if row["preference_changed"] else ""}">{changed} · {direction}</small>'
            f'<small>较原候选 <span class="num">{_text(_power(row["change_in_saving_W"]))}</span> · 节省{increment}</small>'
            '</div></div>')


def _case(row) -> str:
    fields = (("原候选节省 / W", "before_saving_W"), ("新候选节省 / W", "after_saving_W"),
              ("固定对照节省 / W", "other_saving_W"), ("相对原候选增量 / W", "change_in_saving_W"),
              ("新候选 − 固定对照 / W", "margin_after_W"))
    values = ''.join(f'<div><dt>{label}</dt><dd class="num">{_text(row[key])}</dd></div>' for label, key in fields)
    return (f'<details class="cases"><summary>{_text(_condition(row))} · '
            f'<code>{_text(row["scenario_id"])}</code> · 数值与案例身份</summary>'
            f'<p>原 SI 车速 <code>{_text(row["speed_m_s"])}</code> m/s；'
            f'空气密度 <code>{_text(row["rho_kg_m3"])}</code> kg/m³。</p>'
            f'<p>原选择：{_CHOICE[row["preferred_before"]]}；新选择：{_CHOICE[row["preferred_after"]]}。</p>'
            f'<dl class="metrics">{values}</dl>'
            + _identities((("新候选", row["candidate_id"]), ("固定对照", row["other_candidate_id"]),
                           ("旧 case_id", row["before_case_id"]), ("新 case_id", row["after_case_id"]))) + '</details>')


def render_html(result: dict) -> str:
    """Consume one successful screen result; sorting and scaling are display-only."""
    p = result["parameter"]
    rows = sorted(result["scenarios"], key=lambda row: (row["speed_m_s"], row["crr"]))
    label = "质量" if p["name"] == "mass-kg" else "阻力面积 CdA"
    unit = "kg" if p["unit"] == "kg" else "m²"
    candidate = _CHOICE[p["candidate_id"]]
    other = _CHOICE[rows[0]["other_candidate_id"]]
    changed = [row for row in rows if row["preference_changed"]]
    changed_text = '、'.join(_condition(row) for row in changed) if changed else "无工况"
    weaker = any(row["change_in_saving_W"] < 0 for row in rows)
    evolution = ("目标比上一版差：四个工况的初始阻力功率均上升，但相对原基准仍改善。" if weaker else
                 "相对上一版，四个工况的初始阻力功率均降低。")
    extent = max(1, *(int(abs(row["margin_after_W"])) + 1 for row in rows))
    chart = ''.join(_row(row, extent, index == 2) for index, row in enumerate(rows))
    identities = _identities((("原研究内容身份 SHA-256", result["original_study_identity"]),
                              ("新研究内容身份 SHA-256", result["proposal_study_identity"]),
                              ("原输入字节 SHA-256", result["source_sha256"])))
    title = f'{label} {_number(p["previous_override"])} → {_number(p["absolute_target"])} {unit}'
    return ('<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            f'<title>{_text(title)} · 四工况设计取舍</title><style>{_CSS}</style></head><body>'
            '<a class="skip" href="#main">跳至工况对照</a><header>'
            '<div class="eyebrow">RD72 / 初始阻力功率 / 离线提案筛选</div>'
            f'<h1>{candidate}，这次改变了哪些取舍？</h1>'
            f'<p class="target">{label} <span class="num">{_text(_number(p["previous_override"]))}</span> → '
            f'<strong class="new num">{_text(_number(p["absolute_target"]))}</strong> {unit}</p>'
            f'<p class="note">原候选 → 新候选；原基准为 {_text(_number(p["baseline"]))} {unit}。'
            f'固定对照始终为{other}。</p><div class="summary">'
            f'<p><strong>{len(changed)} / 4 个工况改变选择</strong> · {_text(changed_text)}</p>'
            f'<p>{evolution}</p></div>'
            '<p class="note">未校准研究原型 · 来源 assumed · 科学未验证 unvalidated · 结果未知 unknown · 无运行或写回授权</p>'
            '<nav aria-label="报告章节"><a href="#main">四工况对照</a><a href="#audit">数值与案例</a>'
            '<a href="#scope">来源与边界</a></nav></header><main id="main">'
            '<section aria-labelledby="chart-title"><h2 id="chart-title">新候选相对固定对照，多节省多少瓦？</h2>'
            f'<p class="note">负值 ← {other}节省更多 · 0 为等节省 · {candidate}节省更多 → 正值</p>'
            f'<div class="chart" data-extent-w="{extent}"><div class="axis" aria-hidden="true"><span>工况</span><div class="ticks">'
            f'<span>−{extent} W</span><span>0</span><span>+{extent} W</span></div><span>新选择 / 原选择是否改变</span></div>'
            f'{chart}</div><p class="note">四行共用同一线性尺度与零线；条长不设置最小值。'
            '近零差值保留符号与有效数字，图中可能无法分辨。选择沿用精确判定，显示舍入不制造平局。'
            '60 / 100 km/h 为名义标签，计算使用核对区的原 SI 速度。</p>'
            '</section>'
            '<section id="audit"><h2>核对两种基点，以及完整案例映射</h2>'
            '<p class="note">原 / 新候选与固定对照的节省均相对同一个原基准；'
            '增量 change_in_saving_W = 新候选 − 原候选；'
            '优势 margin_after_W = 新候选 − 固定对照。单位均为 W。以下保留结果中的原始数字。</p>'
            + ''.join(_case(row) for row in rows)
            + '</section><section id="scope"><h2>来源与适用边界</h2><div class="boundary">'
            '<p>仅为初始瞬间、静风、平路、正车速、零油门与零制动的解析预估；'
            '一次只改质量或 CdA，模型为 legacy。没有实测标定，不能推断行程能量、油耗、续航或实车精度。</p>'
            f'<p>本页只呈现本次唯一筛选快照；来源 <code>{_text(result["source"])}</code>，'
            f'科学状态 <code>{_text(result["scientific_validation"])}</code>，'
            f'结果 <code>{_text(result["results"])}</code>。'
            f'已启动调用 {_text(result["invocations_started"])}；后续运行未授权，pilot 写回未批准。</p></div>'
            f'<details><summary>核对原、新研究身份与原字节摘要</summary>{identities}</details>'
            '</section></main><footer>可离线阅读与打印 · 无脚本或远程资源 · 执行完成不等于科学验收。'
            '独立复核另行记录。</footer></body></html>\n')
