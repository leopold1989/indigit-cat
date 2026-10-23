from dataclasses import fields

from .record_types import CaseRecord
from .report_data import ReportSnapshot
from .report_primitives import Html, artifact_link, badge, code, details, facts, join, metric_evidence, paragraph, section, table, text
from .schema import Parameter


def parameters(items: tuple[Parameter, ...], caption: str) -> Html:
    return table(caption, ("参数", "值 / SI", "来源", "范围 / 标定声明", "参考（仅文本）"),
                 ((code(item.name), text(str(item.value) + " " + item.unit), badge(item.source),
                   text(str(item.range) + " / " + item.calibration_status), text(item.reference)) for item in items))


def definition_section(snapshot: ReportSnapshot) -> Html:
    definition = snapshot.definition
    variants = join(join((Html("<h3>" + text(kind + " · " + variant.id + " · " + variant.label).value + "</h3>"),
                          parameters(variant.overrides, "显式覆盖；其余继承 baseline")))
                    for kind, variants in (("候选", definition.candidates), ("场景", definition.scenarios)) for variant in variants)
    groups = table("冻结比较组", ("group", "candidates", "scenarios", "varied parameters"),
                   ((code(group.id), text(", ".join(group.candidate_ids)), text(", ".join(group.scenario_ids)),
                     text(", ".join(group.varied_parameters))) for group in definition.comparison_groups))
    targets = table("冻结工程目标（不是科学验收）", ("ID / metric", "约束", "required", "scenarios"),
                    ((text(target.id + " / " + target.metric), text(target.operator + " " + str(target.threshold) + " " + target.unit),
                      text(target.required), text(", ".join(target.scenario_ids))) for target in definition.targets))
    objectives = table("冻结目标方向", ("metric", "direction"),
                       ((code(item.metric), text(item.direction)) for item in definition.objectives))
    limits = facts((field.name, code(getattr(definition.limits, field.name))) for field in fields(definition.limits))
    return section("definition", "02 · 定义与冻结输入", join((
        facts((("study_id", code(definition.study_id)), ("definition schema", code(definition.schema)),
               ("study identity", code(definition.study_identity)), ("model / powertrain", text(definition.model + " / " + definition.powertrain)))),
        parameters(definition.baseline, "Baseline 参数与来源"), variants, groups, targets, objectives,
        details("冻结执行预算", limits), details("完整 canonical definition（仅文本）", code(definition.canonical_json)))))


def status_section(snapshot: ReportSnapshot) -> Html:
    labels = (("执行完成", snapshot.statuses.execution), ("记录完整性", snapshot.statuses.integrity),
              ("数值重放", snapshot.statuses.numerical_reproduction), ("科学验证", snapshot.statuses.scientific_validation),
              ("独立复核", snapshot.statuses.independent_review), ("商业就绪", snapshot.statuses.commercial))
    cells = Html('<dl class="status-grid">' + "".join('<div class="status-cell"><dt>' + text(label).value +
                 "</dt><dd>" + badge(state).value + "</dd></div>" for label, state in labels) + "</dl>")
    return section("status", "01 · 状态边界", join((cells, paragraph(
        "本报告重新核查当前本地记录，不执行求解器或数值重放。完整性通过、工程目标 pass、有限样本前沿与截图通过都不是科学验收。"),
        facts((("classification", code(snapshot.classification)), ("verified index SHA-256", code(snapshot.index_sha256)))))))


def case_metrics(case: CaseRecord) -> Html:
    sources = facts((("CSV", artifact_link(case.csv)), ("manifest", artifact_link(case.manifest))))
    return join((facts((("case_id", code(case.case_id)), ("model version / CSV schema", text(case.model_version + " / " + case.csv_schema)),
                        ("record / execution", join((badge(case.status), text(" / "), badge(case.execution_status)))),
                        ("rows / actual endpoint s", text(str(case.row_count) + " / " + str(case.end_time_s))),
                        ("hash / semantic matches", text(str(case.hash_matches) + " / " + str(case.semantic_matches))),
                        ("reason", text(case.reason)))), sources,
                 table("原始指标 · " + case.candidate_id + " / " + case.scenario_id, ("指标、状态、来源",),
                       ((metric_evidence(metric),) for metric in case.metrics))))


def records_section(snapshot: ReportSnapshot) -> Html:
    cases = []
    for case in snapshot.records.cases:
        planned = next(item for item in snapshot.plan.cases if item.case_id == case.case_id)
        cases.append(join((Html("<h3>" + text(case.candidate_id + " / " + case.scenario_id).value + "</h3>"),
                           details("实际冻结 case options", facts((name, code(value)) for name, value in planned.options)),
                           case_metrics(case))))
    return section("records", "03 · Case 与原始指标", join(cases))


def targets_section(snapshot: ReportSnapshot) -> Html:
    evaluation = snapshot.evaluation
    cases = join(join((Html("<h3>" + text(case.candidate_id + " / " + case.scenario_id).value + "</h3>"),
                       facts((("case feasibility", badge(case.feasibility.status)), ("reason", text(case.feasibility.reason)))),
                       table("工程目标判定", ("target / required", "约束 / reduction", "判定 / reason", "原始指标证据"),
                             ((text(item.target.id + " / " + str(item.target.required)),
                               text(item.target.operator + " " + str(item.target.threshold) + " " + item.target.unit + " / " + item.reduction),
                               join((badge(item.status), paragraph(item.reason_code + ": " + item.reason))), metric_evidence(item.evidence))
                              for item in case.targets)))) for case in evaluation.cases)
    candidates = table("保守跨场景摘要（不用于逐场景前沿筛选）", ("candidate", "scenario set", "feasibility", "reason"),
                       ((code(item.candidate_id), text(", ".join(item.scenario_ids)), badge(item.feasibility.status),
                         text(item.feasibility.reason)) for item in evaluation.candidates))
    return section("targets", "04 · 工程目标与可行性", join((badge(evaluation.declaration_status),
        paragraph("required 目标必须全部通过。无 required 目标、未知或能力不适用不构成可行；不跨场景聚合数值。"), cases, candidates)))


def provenance_section(snapshot: ReportSnapshot) -> Html:
    index = snapshot.records
    artifacts = facts((label, artifact_link(binding)) for label, binding in (
        ("definition", index.definition), ("plan", index.plan), ("execution", index.execution),
        ("execution start", index.execution_start), ("build receipt", index.build_receipt)))
    provenance = facts((field.name, code(getattr(snapshot.provenance, field.name))) for field in fields(snapshot.provenance))
    return section("sources", "07 · 证据与历史来源", join((artifacts,
        paragraph("以下路径、哈希关联说明与命令来源均为历史文本，不链接、不执行，也不要求旧机器路径仍存在。Operator provenance 不是签名供应链证明。"),
        provenance)))
