from typing import Final

STYLE: Final = """
:root {
  color-scheme: light dark;
  --canvas:#f4f6f8; --panel:#ffffff; --ink:#172431; --muted:#495969;
  --rule:#a1adba; --link:#005b53; --wash:#e8f1ef;
  --caution:#754100; --caution-wash:#fff3dc;
  --danger:#a22222; --danger-wash:#fff0ef; --focus:#9c4600;
  --s1:.25rem; --s2:.5rem; --s3:.75rem; --s4:1rem;
  --s6:1.5rem; --s8:2rem; --s12:3rem;
  --r1:.25rem; --r2:.5rem;
  --body:1rem; --secondary:.875rem; --label:.75rem;
  --h1:clamp(1.75rem,4vw,2.5rem); --h2:1.5rem; --h3:1.125rem;
  font-family:"Segoe UI","Microsoft YaHei UI","PingFang SC",system-ui,sans-serif;
  font-size:16px; line-height:1.65;
}
@media(prefers-color-scheme:dark) {
  :root {
    --canvas:#111923; --panel:#1c2937; --ink:#edf3fa; --muted:#bbc9d8;
    --rule:#6e8093; --link:#73e0c3; --wash:#203c37;
    --caution:#f2c47d; --caution-wash:#3b3020;
    --danger:#ffb4ab; --danger-wash:#442b2b; --focus:#ffc37c;
  }
}
@media(max-width:40rem) {
  :root { --body:1.0625rem; --secondary:.9375rem; }
}
* { box-sizing:border-box; }
body { margin:0; color:var(--ink); background:var(--canvas); font-size:var(--body); }
.document { max-inline-size:80rem; margin-inline:auto; padding:clamp(var(--s4),3vw,var(--s12)); }
header { padding-block:var(--s8); }
h1,h2,h3,p { margin:0; }
h1 { font-size:var(--h1); line-height:1.25; overflow-wrap:anywhere; }
h2 { font-size:var(--h2); line-height:1.35; margin-block-end:var(--s6); }
h3 { font-size:var(--h3); line-height:1.5; margin-block:var(--s6) var(--s3); }
p { margin-block:var(--s3); max-inline-size:72ch; }
.eyebrow,.scroll-hint,footer { color:var(--muted); font-size:var(--secondary); }
.eyebrow { margin-block-end:var(--s3); }
.classification { color:var(--caution); font-weight:700; }
section { background:var(--panel); border:1px solid var(--rule); border-radius:var(--r2);
  padding:var(--s6); margin-block:var(--s6); min-inline-size:0; }
.status-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(16rem,100%),1fr)); gap:var(--s4); }
.status-cell { background:var(--canvas); padding:var(--s4); border-radius:var(--r1); min-inline-size:0; }
.status-cell dt { font-weight:600; margin-block-end:var(--s2); }
.status-cell dd { margin:0; }
nav { display:flex; flex-wrap:wrap; gap:var(--s2) var(--s4); padding-block:var(--s4); border-block:1px solid var(--rule); }
a { color:var(--link); text-underline-offset:var(--s1); overflow-wrap:anywhere; }
a:hover { text-decoration-thickness:2px; }
a:active { color:var(--ink); }
nav a,summary { min-block-size:2.75rem; padding-block:var(--s2); }
nav a { display:inline-flex; align-items:center; justify-content:center; min-inline-size:2.75rem; padding-inline:var(--s2); }
.artifact-link { display:inline-block; min-block-size:2.75rem; max-inline-size:100%; padding:var(--s2) var(--s1); }
:focus-visible { outline:3px solid var(--focus); outline-offset:3px; }
.skip { position:absolute; inset-inline-start:var(--s4); inset-block-start:var(--s2);
  background:var(--panel); padding:var(--s3); transform:translateY(-200%); }
.skip:focus { transform:none; }
.badge { display:inline-block; padding:var(--s1) var(--s2); border-radius:var(--r1);
  font-size:var(--secondary); overflow-wrap:anywhere; font-weight:600; }
.neutral { background:var(--wash); color:var(--ink); }
.caution { background:var(--caution-wash); color:var(--caution); }
.danger { background:var(--danger-wash); color:var(--danger); }
.table-region { max-inline-size:100%; overflow-x:auto; margin-block-end:var(--s6); }
table { inline-size:100%; border-collapse:collapse; font-size:var(--secondary); line-height:1.6; }
caption { text-align:start; font-weight:600; color:var(--ink); padding:var(--s3) var(--s2); }
th,td { text-align:start; vertical-align:top; padding:var(--s3); border-block-end:1px solid var(--rule);
  min-inline-size:8rem; overflow-wrap:anywhere; }
th { background:var(--canvas); font-weight:600; }
code { font-family:Consolas,ui-monospace,monospace; overflow-wrap:anywhere; white-space:pre-wrap; }
.facts { margin:var(--s3) 0; font-size:var(--secondary); }
.facts>div { margin-block:var(--s2); }
.facts dt { color:var(--muted); }
.facts dd { margin:0; overflow-wrap:anywhere; }
.metric-value { font-variant-numeric:tabular-nums; font-size:var(--body); margin-block:var(--s2); }
summary { cursor:pointer; color:var(--link); text-decoration:underline; text-underline-offset:var(--s1); }
details { margin-block:var(--s3); }
footer { padding-block:var(--s6); }
"""


ROAD_LOAD_STYLE: Final = """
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

.decision-chart { margin: 0 0 1.8rem; border-block: 1px solid var(--line); padding-block: 1rem }
.decision-chart figcaption { font-weight: 650 }
.decision-chart .note { margin: .5rem 0 .9rem }
.decision-chart ol { list-style: none; margin: 0; padding: 0 }
.decision-chart li { display: grid; grid-template-columns: 13rem minmax(0,1fr) 14rem;
  align-items: center; gap: .75rem; padding-block: .55rem; border-top: 1px solid var(--line) }
.decision-condition,.decision-value { font-size: .88rem; overflow-wrap: anywhere; min-width: 0 }
.decision-condition small { display: block; color: var(--sub); font-size: .78rem }
.decision-value { text-align: right }
.decision-plot { width: 100%; height: 1.5rem; overflow: visible }
.decision-plot rect { fill: var(--ink) }
.decision-plot line { stroke: var(--sub); stroke-width: 1; vector-effect: non-scaling-stroke }
.decision-scale { display: flex; justify-content: space-between; margin-inline: 13.75rem 14.75rem;
  font: .78rem/1.5 Consolas,monospace }
@media screen and (max-width: 50rem) {
  .decision-chart li { grid-template-columns: minmax(0,1fr) minmax(0,1fr); gap: .4rem .75rem }
  .decision-plot { grid-column: 1 / -1; grid-row: 2 }
  .decision-value { grid-column: 2; grid-row: 1 }
  .decision-scale { margin-inline: 0 }
}
@media print {
  .decision-chart { break-inside: avoid }
  .decision-chart li { grid-template-columns: 10rem minmax(0,1fr) 12rem; gap: .5rem }
  .decision-scale { margin-inline: 10.5rem 12.5rem }
  .decision-plot rect { fill: #000 }
  .decision-plot line { stroke: #000 }
}
"""
