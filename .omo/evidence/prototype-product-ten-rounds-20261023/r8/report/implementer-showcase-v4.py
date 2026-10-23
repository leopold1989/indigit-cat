from tools.design_study.report_primitives import Html, artifact_link, badge, code, details, facts, join, paragraph, section, table, text
from tools.design_study.report_style import STYLE
from tools.design_study.record_types import Artifact

states = join((badge("complete"), text(" "), badge("unknown"), text(" "), badge("failed"), text(" "), badge("inapplicable")))
evidence = facts((("SHA-256", code("0123456789abcdef" * 4)),
                  ("CJK / external text", text('<script>alert("中文")</script> 未校准研究原型：这是纯文本，不执行。'))))
navigation = Html('<nav aria-label="组件章节"><a href="#states">状态</a><a href="#evidence">证据</a><a href="#actions">链接与详情</a></nav>')
body = join((navigation, section("states", "Primitive 状态 / 不代表科学验收", states),
             section("evidence", "证据表、长哈希与 CJK", table("软件状态夹具（不是 native 记录）", ("对象", "状态", "证据"),
                        ((text("正常 / default"), badge("complete"), evidence),
                         (text("缺失 / unknown"), badge("unknown"), text(None)),
                         (text("错误 / error"), badge("failed"), text("保留失败，不能变成默认成功"))))),
             section("actions", "链接与原生 summary", join((paragraph("用 Tab 聚焦链接、表格区域和 summary；Enter 展开详情。"),
                        artifact_link(Artifact("implementer-primitive-source 中文.csv", 20, "a" * 64)),
                        details("展开来源详情 / summary", evidence))))))
print('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
      '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
      '<title>R8 primitive state harness v4</title><style>' + STYLE + '</style></head><body><div class="document"><header><h1>报告基础组件 / 状态夹具</h1>'
      '<p>仅供组件视觉核查，不是研究报告或科学证据。</p></header><main>' + body.value + '</main></div></body></html>')
