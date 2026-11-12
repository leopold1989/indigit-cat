#include "vehicle/prototype_measurement_plan.hpp"

#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using namespace vehicle::prototype;

void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}

UncertaintyAnalysis analysis() {
    UncertaintyAnalysis result;
    result.status = UncertaintyStatus::Analyzed;
    result.analysisId = "uncertainty-analysis-1";
    result.sensitivities = {
        {"case-7", "lap_time", "base", "tire_grip", SensitivityStatus::Estimated,
         2.0, 2.5, 0.8, 1.2, 8, 0, 0},
        {"case-7", "lap_time", "base", "mass", SensitivityStatus::Estimated,
         1.0, 1.5, 1400, 1600, 8, 0, 0},
        {"case-7", "lap_time", "base", "paint", SensitivityStatus::Estimated,
         0, 0, 0, 1, 8, 0, 0}};
    result.rankingFlips = {
        {"case-7", "lap_time", "base", "light", "high", "tire_grip", 10, 11},
        {"case-7", "lap_time", "base", "light", "high", "mass", 9, 11}};
    result.influencedParameters = {"mass", "tire_grip"};
    return result;
}

MeasurementEvidence evidence(std::string id, std::string parameter,
                             std::string version) {
    return {std::move(id), "case-7", std::move(parameter), std::move(version),
            "on-track measurement", "steady-state corner", "lateral force",
            "calibrated load cell and tire log", "rank the bounded candidates", 1};
}

void traceablePriority() {
    const std::vector<MeasurementEvidence> evidenceItems = {
        evidence("evidence-paint", "paint", "v1"),
        evidence("evidence-mass", "mass", "v1"),
        evidence("evidence-tire", "tire_grip", "v1")};
    const auto plan = planMeasurements(analysis(), evidenceItems);
    require(plan.status == MeasurementPlanStatus::Ready &&
                plan.recommendations.size() == 3,
            "estimated sensitivities with evidence produce a measurement plan");
    require(plan.recommendations.back().parameterId == "paint",
            "zero-influence parameter ranks after ranking deciding parameters");
    require(plan.recommendations.front().parameterId == "mass" ||
                plan.recommendations.front().parameterId == "tire_grip",
            "ranking-deciding tire/mass uncertainty leads the plan");
    for (const auto& recommendation : plan.recommendations) {
        require(recommendation.caseId == "case-7" &&
                    !recommendation.parameterId.empty() &&
                    !recommendation.evidenceId.empty(),
                "recommendation binds original case, parameter and evidence");
        require(recommendation.sampledEffect.has_value(),
                "estimated effect is attached without becoming a monetary benefit");
        require(!recommendation.validated && !recommendation.returnOnInvestment &&
                    !recommendation.cost,
                "recommendation is not validated and missing cost creates no ROI");
    }
    require(plan.evidenceBindings.size() == 3,
            "every used evidence version is bound into the plan");
    require(measurementPlanIsCurrent(plan, evidenceItems),
            "plan is current for the bound evidence versions");
    auto updated = evidenceItems;
    updated[2].version = "v2";
    require(!measurementPlanIsCurrent(plan, updated),
            "new measurement evidence version invalidates the plan");
    std::cout << "traceable_priority first=" << plan.recommendations.front().parameterId
              << " last=" << plan.recommendations.back().parameterId
              << " validated=false roi=absent\n";
}

void noEvidence() {
    UncertaintyAnalysis empty;
    const auto noAnalysis = planMeasurements(empty, {});
    require(noAnalysis.status == MeasurementPlanStatus::InsufficientEvidence &&
                noAnalysis.recommendations.empty() &&
                noAnalysis.evidenceBindings.empty(),
            "empty analysis emits no recommendation or numeric benefit");

    const std::vector<MeasurementEvidence> confidentProse = {
        evidence("evidence-prose", "mass", "essay-1")};
    const auto proseOnly = planMeasurements(empty, confidentProse);
    require(proseOnly.status == MeasurementPlanStatus::InsufficientEvidence &&
                proseOnly.recommendations.empty(),
            "confident prose without structured analysis cannot become validated evidence");

    const auto noEvidencePlan = planMeasurements(analysis(), {});
    require(noEvidencePlan.status == MeasurementPlanStatus::InsufficientEvidence &&
                noEvidencePlan.recommendations.empty(),
            "structured sensitivity without evidence remains insufficient");
    std::cout << "no_evidence recommendations=0 validated=false roi=absent\n";
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "traceable_priority")
            traceablePriority();
        else if (name == "no_evidence")
            noEvidence();
        else
            return 2;
        std::cout << "prototype_measurement." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
