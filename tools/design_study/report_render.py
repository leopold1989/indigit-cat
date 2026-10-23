from html import escape

from .report_analysis import comparison_section, sensitivity_section
from .report_data import ReportSnapshot
from .report_primitives import join
from .report_sections import definition_section, provenance_section, records_section, status_section, targets_section
from .report_style import STYLE


def render_report(snapshot: ReportSnapshot) -> bytes:
    """Render a trusted immutable snapshot; all external text is escaped, only validated artifacts become local links."""
    sections = join((status_section(snapshot), definition_section(snapshot), records_section(snapshot),
                     targets_section(snapshot), comparison_section(snapshot), sensitivity_section(snapshot), provenance_section(snapshot)))
    navigation = "".join('<a href="#' + identifier + '">' + label + "</a>" for identifier, label in (
        ("status", "状态"), ("definition", "冻结输入"), ("records", "原始指标"), ("targets", "工程目标"),
        ("comparison", "有限前沿"), ("sensitivity", "敏感度"), ("sources", "证据来源")))
    html = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="description" content="本地纵向设计研究的当前记录、工程目标与有限样本审阅；未校准研究原型。">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'none\'; '
            'style-src \'unsafe-inline\'; img-src \'none\'; base-uri \'none\'; form-action \'none\'">'
            '<title>纵向研究审阅 · ' + escape(snapshot.definition.title, quote=True) + '</title><style>' + STYLE + '</style></head>'
            '<body><a class="skip" href="#main">跳至报告正文</a><div class="document"><header>'
            '<p class="eyebrow">LOCAL / OFFLINE · LONGITUDINAL STUDY</p><h1>纵向设计研究审阅</h1>'
            '<p>' + escape(snapshot.definition.title, quote=True) + '</p><p class="classification">未校准研究原型</p>'
            '<p>当前已核查记录的静态审阅视图 · 不执行求解器 · 不签发科学或商业批准</p></header>'
            '<nav aria-label="报告章节">' + navigation + '</nav><main id="main">' + sections.value + '</main>'
            '<footer>只描述冻结定义与生成时的有限记录。原 CSV、manifest 与执行收据须随报告一起保留；'
            '工程可行性、数值复现、科学验证、独立复核与商业状态各自独立，任何一项不得代替其他项。</footer>'
            '</div></body></html>')
    return html.encode("utf-8")
