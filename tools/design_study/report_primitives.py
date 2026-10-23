from dataclasses import dataclass
from html import escape
from pathlib import PurePosixPath, PureWindowsPath
from typing import Iterable
from urllib.parse import quote

from .errors import ErrorCode, StudyError
from .record_types import Artifact, Metric


@dataclass(frozen=True, slots=True)
class Html:
    value: str


def text(value: str | float | int | bool | None) -> Html:
    return Html(escape("缺失" if value is None else str(value), quote=True))


def join(parts: Iterable[Html]) -> Html:
    return Html("".join(part.value for part in parts))


def code(value: str | float | int | None) -> Html:
    return Html("<code>" + text(value).value + "</code>")


def paragraph(value: str) -> Html:
    return Html("<p>" + text(value).value + "</p>")


def badge(value: str) -> Html:
    failure = value in {"fail", "failed", "infeasible", "invalid", "incompatible"}
    neutral = value in {"complete", "completed", "available", "pass", "feasible", "frontier", "compared", "analyzed"}
    tone = "danger" if failure else "neutral" if neutral else "caution"
    return Html('<span class="badge ' + tone + '">' + text(value).value + "</span>")


def details(label: str, body: Html) -> Html:
    return Html("<details><summary>" + text(label).value + "</summary>" + body.value + "</details>")


def facts(items: Iterable[tuple[str, Html]]) -> Html:
    return Html('<dl class="facts">' + "".join("<div><dt>" + text(label).value + "</dt><dd>" + value.value + "</dd></div>"
                                             for label, value in items) + "</dl>")


def artifact_link(binding: Artifact | None) -> Html:
    """Only snapshot-validated local artifacts are linkable; historical provenance is plain text."""
    if binding is None:
        return text(None)
    relative = binding.path
    path = PurePosixPath(relative)
    if (not relative or "\\" in relative or path.is_absolute() or PureWindowsPath(relative).drive
            or any(part in {"", ".", ".."} for part in relative.split("/"))):
        raise StudyError(ErrorCode.INPUT, relative, "report links require validated study-relative artifact paths")
    href = "./" + quote(relative, safe="/")
    return Html('<a class="artifact-link" href="' + href + '">' + text(relative).value + "</a>" +
                facts((("SHA-256", code(binding.sha256)), ("bytes", code(binding.size_bytes)))).value)


def table(caption: str, headers: tuple[str, ...], rows: Iterable[tuple[Html, ...]]) -> Html:
    heading = "<thead><tr>" + "".join('<th scope="col">' + text(value).value + "</th>" for value in headers) + "</tr></thead>"
    body = "".join("<tr>" + "".join("<td>" + cell.value + "</td>" for cell in row) + "</tr>" for row in rows)
    if not body:
        body = '<tr><td colspan="' + str(len(headers)) + '">无条目 / absent</td></tr>'
    return Html('<p class="scroll-hint">表格超出可用宽度时，可聚焦表格区域并横向滚动。</p>'
                '<div class="table-region" role="region" tabindex="0" aria-label="' + text(caption).value + '">'
                '<table class="evidence-table"><caption>' + text(caption).value + "</caption>" + heading + "<tbody>" + body + "</tbody></table></div>")


def section(identifier: str, title: str, body: Html) -> Html:
    return Html('<section id="' + text(identifier).value + '"><h2>' + text(title).value + "</h2>" + body.value + "</section>")


def metric_evidence(metric: Metric | None) -> Html:
    if metric is None:
        return join((badge("unknown"), text(" 缺失指标证据")))
    lineage = facts((("case_id", code(metric.case_id)), ("column", code(metric.column)),
                     ("data row (zero-based)", code(metric.row)), ("actual endpoint / s", code(metric.end_time_s)),
                     ("reduction", text(metric.method)), ("frame / mechanical meaning", text(metric.frame)),
                     ("CSV SHA-256", code(metric.csv_sha256)), ("reason", text(metric.reason))))
    return join((code(metric.name), Html('<div class="metric-value">'), text(metric.value), text(" " + metric.unit),
                 Html("</div>"), badge(metric.state), details("指标来源与归约 / lineage", lineage)))
