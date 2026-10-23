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
