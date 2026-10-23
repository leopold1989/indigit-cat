from .comparison_types import ScenarioComparison
from .report_data import ReportSnapshot
from .report_primitives import Html, badge, code, details, facts, join, metric_evidence, paragraph, section, table, text
from .sensitivity_types import SensitivityAnalysis


def comparison_table(comparison: ScenarioComparison) -> Html:
    scope = comparison.scope
    return join((facts((("group / scenario", text(scope.group_id + " / " + scope.scenario_id)),
                        ("declared candidates", text(", ".join(scope.candidate_ids))),
                        ("varied parameters", text(", ".join(scope.varied_parameters))),
                        ("comparison status", badge(comparison.status)), ("reason", text(comparison.reason)),
                        ("incompatible fields", text(", ".join(comparison.incompatible_fields))),
                        ("frontier case IDs (ties retained)", code(", ".join(comparison.frontier) or "empty")))),
                 table("有限样本比较 · " + scope.group_id + " / " + scope.scenario_id,
                       ("candidate / case", "筛选与支配关系", "objective 原始证据"),
                       ((join((code(item.candidate_id), facts((("case_id", code(item.case_id)),
                                                               ("model / powertrain", text(item.model + " / " + item.powertrain)),
                                                               ("model version / schema", text(item.model_version + " / " + item.csv_schema)),
                                                               ("actual endpoint / s", code(item.actual_endpoint_s)))))),
                         join((badge(item.disposition), facts((("case feasibility", badge(item.feasibility.status)),
                                                               ("feasibility reason", text(item.feasibility.reason)),
                                                               ("dominated by case IDs", code(", ".join(item.dominated_by) or "none")))),
                               join(paragraph(reason.code + ": " + reason.detail) for reason in item.reasons))),
                         join(metric_evidence(metric) for metric in item.objective_evidence)) for item in comparison.entries))))


def comparison_section(snapshot: ReportSnapshot) -> Html:
    return section("comparison", "05 · 有限样本可行前沿", join((badge(snapshot.comparison.status),
        paragraph(snapshot.comparison.interpretation),
        paragraph("逐声明组与场景使用各 case 的可行性。兼容性差异时保守拒绝整组比较并列出字段；不选择任意子组，也不宣称全局最优。"),
        join(comparison_table(item) for item in snapshot.comparison.comparisons))))


def sensitivity_analysis(analysis: SensitivityAnalysis) -> Html:
    declaration = analysis.declaration
    mapping = table("冻结 family × level 映射", ("family", "level", "candidate"),
                    ((code(family.id), code(level), code(candidate)) for family in declaration.families
                     for level, candidate in family.candidates))
    scenarios = []
    for scenario in analysis.scenarios:
        samples = table("实际样本 · " + scenario.scenario_id, ("family / level / candidate", "实际输入", "case / 状态", "原始指标证据"),
                        ((text(item.family_id + " / " + item.level + " / " + item.candidate_id),
                          text(str(item.parameter_value) + " " + item.parameter_unit),
                          join((code(item.case_id), badge(item.record_status), badge(item.execution_status),
                                facts((("valid", text(item.valid)), ("feasibility", badge(item.feasibility.status)),
                                       ("reason", text(item.reason)), ("feasibility reason", text(item.feasibility.reason)))))),
                          metric_evidence(item.evidence)) for item in scenario.samples))
        responses = table("相对实际 baseline 的局部差分 · " + scenario.scenario_id,
                          ("family / level", "baseline → point / 实际值", "Δinput / Δoutput", "商 / 状态"),
                          ((text(item.family_id + " / " + item.level),
                            facts((("baseline case", code(item.baseline.case_id)), ("point case", code(item.point.case_id)),
                                   ("baseline input", text(str(item.baseline.parameter_value) + " " + item.input_unit)),
                                   ("point input", text(str(item.point.parameter_value) + " " + item.input_unit)),
                                   ("baseline metric", metric_evidence(item.baseline.evidence)),
                                   ("point metric", metric_evidence(item.point.evidence)))),
                            facts((("Δinput", text(str(item.delta_input) + " " + item.input_unit)),
                                   ("Δoutput", text(str(item.delta_output) + " " + item.output_unit)))),
                            join((text(str(item.quotient) + " " + item.quotient_unit), badge(item.state), paragraph(item.reason))))
                           for item in scenario.responses))
        ranking = scenario.ranking
        pairs = table("匹配 level 的 family 排名关系", ("family pair", "level relations", "state"),
                      ((text(item.family_a + " / " + item.family_b),
                        facts((relation.level, text(relation.relation)) for relation in item.relations), badge(item.state))
                       for item in ranking.pairs))
        stability = facts((("ranking direction", text(ranking.direction)), ("ranking stability", badge(ranking.state)),
                           ("reason", text(ranking.reason)), ("numerical robustness", badge(ranking.numerical_robustness)),
                           ("limitation", text(ranking.limitation)), ("frontier stability", badge(scenario.frontier_state))))
        fronts = join(join((facts((("matched level", code(front.level)),
                                   ("frontier families", text(", ".join(front.frontier_families) or "empty")))),
                            details("该 level 的完整前沿与排除证据", comparison_table(front.comparison)))) for front in scenario.fronts)
        scenarios.append(join((Html("<h3>" + text(declaration.id + " / " + scenario.scenario_id).value + "</h3>"),
                               samples, responses, stability, pairs, fronts)))
    return join((facts((("declaration ID / group", text(declaration.id + " / " + declaration.group_id)),
                        ("parameter / metric", text(declaration.parameter + " / " + declaration.metric)),
                        ("baseline level", code(declaration.baseline_level)), ("ordered levels", text(", ".join(declaration.levels))),
                        ("analysis state", badge(analysis.state)))), mapping, join(scenarios)))


def sensitivity_section(snapshot: ReportSnapshot) -> Html:
    return section("sensitivity", "06 · 一因素敏感度与匹配族稳定性", join((badge(snapshot.sensitivity_status),
        paragraph("level 只是匹配标签，不表示各 family 的输入差值相同。使用实际 baseline 与原始指标；零扰动、缺失或非有限派生算术保持显式失败。"),
        paragraph("记录点排名不证明数值鲁棒性：当前无解误差、输入不确定性界或置信区间，numerical robustness 保持 undetermined。"),
        join(sensitivity_analysis(item) for item in snapshot.sensitivities))))
