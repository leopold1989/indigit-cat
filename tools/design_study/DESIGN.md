# Offline study review report design contract

Scope: the REQ-039.8 design-study HTML report family only. This is a new extracted
contract, not a claim that the repository already had a global design system.

## 0. Research and decisions

The approved branch is extraction of local report conventions with reusable
primitives. `src/experiment_report.cpp:516` supplies the self-contained technical
document, provenance tables and offline CSP precedent; its accent stripes are
not carried forward. `tools/cfd/smoke_viewer.html` supplies semantic light/dark
colors, system typography and visible focus. `tools/design-review/styles.css`
supplies the graphite/mint/amber vocabulary and CJK system-font stack. Neither
prototype is imported or retrofitted. No third-party art, font or component code
is used. StyleGallery retrieval and brand/image research are not used: the
approved local extraction resolves the document/table spatial problem.

## 1. Atmosphere and identity

A quiet engineering review ledger: paper-like panels, ink headings, restrained
teal links, amber uncertainty and red failures. The distinctive first read is
six separately labelled status cells beside an unmistakable
“未校准研究原型” classification, not a single approval score. Primary tasks are
finding a case, checking its actual metric and tracing it to local evidence.
Readers include Chinese-speaking engineers, keyboard-only reviewers and readers
who need larger text or cannot distinguish status colors.

## 2. Semantic colors

| Token | Light | Dark | Role |
|---|---|---|---|
| canvas | #f4f6f8 | #111923 | document backdrop |
| panel | #ffffff | #1c2937 | readable evidence surface |
| ink | #172431 | #edf3fa | headings and primary content |
| muted | #495969 | #bbc9d8 | secondary explanations |
| rule | #a1adba | #6e8093 | neutral rules and boundaries |
| link | #005b53 | #73e0c3 | actionable local links |
| wash | #e8f1ef | #203c37 | non-approval emphasis |
| caution | #754100 | #f2c47d | unknown/not-assessed text |
| caution-wash | #fff3dc | #3b3020 | uncertainty surface |
| danger | #a22222 | #ffb4ab | explicit failure text |
| danger-wash | #fff0ef | #442b2b | failure surface |
| focus | #9c4600 | #ffc37c | keyboard focus ring only |

Follow the system `prefers-color-scheme`; no theme switch or network assets.
Status is always stated in text, never conveyed by color alone. Engineering
target pass is not scientific validation. Raw provenance strings never become
actions, even if they look like URLs.

## 3. Typography

Body: `Segoe UI`, `Microsoft YaHei UI`, `PingFang SC`, system-ui, sans-serif;
mono: Consolas, ui-monospace, monospace. No font downloads. Base 16px/1.65;
secondary 14px/1.65; table 14px/1.6; small labels 12px/1.6; section title 24px/1.35;
subheading 18px/1.5; page title clamp(28px, 4vw, 40px)/1.25. Weights 400/600/700.
At viewport widths up to 40rem, body is 17px and secondary/table text is 15px;
the 16px root and all desktop size/spacing contracts remain unchanged.
Prose max 72ch. Numeric cells use tabular numerals. Machine identifiers remain
selectable and wrap anywhere; prose uses natural CJK line breaking. Missing
numeric values are labelled, never replaced with zero. Float text retains the
Python round-trip value; no rounded display becomes an analysis input.

## 4. Spacing, layout and scroll ownership

Spacing scale: 4, 8, 12, 16, 24, 32, 48px (CSS rem tokens). Document max 80rem,
centered; page inset clamp(16px, 3vw, 48px). Use stack for vertical rhythm,
cluster for wrapping navigation, content-limiter for explanatory prose and an
intrinsic grid `repeat(auto-fit,minmax(min(16rem,100%),1fr))` for status cells.
The document owns vertical scroll; nothing is fixed or sticky. Each evidence
table region alone owns horizontal overflow, is keyboard-focusable and named,
and carries a visible horizontal-scroll hint. No nested vertical scroll, hidden
data, fixed heights, or whole-page minimum width. Empty, long-label, CJK and
unbroken hash states use the same primitives. Header/footer stay in source order.

## 5. Reusable primitives and states

`text` is escaped content; `code` is escaped machine identity. `paragraph`,
`section`, `table` and `details` compose semantic document structure. `badge`
uses neutral, caution or danger text+wash, never a colored edge. `artifact_link`
accepts only validated study-relative artifact paths and prefixes encoded links
with `./`; provenance references are inert text. `metric_evidence` preserves
value, state, unit, method, column, zero-based data-row index, actual endpoint,
frame, CSV hash and reason wherever a metric is consumed.

Tables have captions and scoped column headers; scroll regions have names.
Details have native keyboard-operable summaries. Links are underlined; hover
strengthens the underline, active uses ink, focus-visible has a 3px ring with
3px offset. No disabled control, loading screen or asynchronous operation is
present in a static report. Absent declarations, partial/missing records,
inapplicable metrics, failed targets and undetermined rankings remain explicit.
The behavioral test fixtures form the state harness; browser acceptance of that
harness and real reports belongs to root's fresh authorized browser QA, not HTML parsing.

## 6. Interaction and motion

Only local section navigation, source links, horizontal table scroll and native
details disclosure. No JavaScript, animation, hover motion, timers, forms,
sorting, fake filtering or approval action. Reduced-motion users receive the
same static surface. A skip link reaches the main report. Links and summaries
have minimum 44px hit height. Navigation links additionally have minimum 44px
width (44×44px targets), centered labels and 8px inline padding. The dedicated `artifact-link` primitive is an
inline block with bounded width, so source anchors outside navigation receive
the same target height and long filenames wrap without widening the document.
Evidence cells are selectable, not controls.

## 7. Depth and radii

Borders-only depth: neutral 1px rules, no shadows, gradients, colored sidebars,
accent card outlines or decorative pseudo-elements. Panel radius 8px, badge
radius 4px. Status meaning lives in labels and tonal washes. Focus rings are
the keyboard accessibility exception, not persistent card decoration.

## 8. Accessibility, evidence and accepted debt

Use zh-CN, title, viewport, header/nav/main/footer landmarks, hierarchical
headings, explicit units, descriptive source labels and visible focus. All
content is present without scripts. No visual PASS is inferred from tests.
The user's latest 2026-10-24 authorization permits another isolated browser for
acceptance, superseding the earlier Vessel-only/limited-matrix allowance. Root
owns actual installed Chromium through the guarded omowright loader, with a new
task-owned profile and cleanup, not the user's browser profile. Check actual
desktop/phone reflow, DPR/touch, light/dark, keyboard and inert text where the
browser supports them; unsupported checks stay explicit, never inferred PASS.
The Vessel Premium failures remain historical evidence, not a current waiver.
Lighthouse/screen-reader/print/PDF measurements are not supplied by this stdlib
increment and must not be claimed. No new browser/tool dependency is introduced.
Scientific validation stays unvalidated; independent/cross-family review and
commercial readiness remain separate, unverified/not assessed states.
