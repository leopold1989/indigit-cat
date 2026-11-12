#include "vehicle/prototype_measurement_plan.hpp"

#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>
#include <stdexcept>
#include <tuple>

namespace vehicle::prototype {
namespace {

[[noreturn]] void invalid(std::string_view path, std::string_view diagnostic) {
    throw std::invalid_argument("prototype measurement plan " + std::string(path) +
                                ": " + std::string(diagnostic));
}

void text(std::string& bytes, std::string_view value) {
    bytes += std::to_string(value.size()) + ":" + std::string(value);
}

struct FactorPriority {
    std::string caseId;
    std::string parameterId;
    double effect = 0;
    std::size_t flips = 0;
};

} // namespace

MeasurementPlan planMeasurements(
    const UncertaintyAnalysis& uncertainty,
    std::span<const MeasurementEvidence> evidence) {
    std::map<std::string, const MeasurementEvidence*, std::less<>> evidenceById;
    for (std::size_t i = 0; i < evidence.size(); ++i) {
        const auto& value = evidence[i];
        const auto path = "evidence[" + std::to_string(i) + "]";
        if (value.id.empty() || value.caseId.empty() || value.parameterId.empty() ||
            value.version.empty() || value.method.empty() || value.scenario.empty() ||
            value.observable.empty() || value.inputRequirement.empty() ||
            value.intendedUse.empty())
            invalid(path, "all traceability fields must be nonblank");
        if (!std::isfinite(value.observability) || value.observability < 0 ||
            value.observability > 1)
            invalid(path + ".observability", "must be finite and within [0,1]");
        if (!evidenceById.emplace(value.id, &value).second)
            invalid(path + ".id", "evidence identity must be unique");
    }

    MeasurementPlan plan;
    plan.uncertaintyAnalysisId = uncertainty.analysisId;
    if (uncertainty.status != UncertaintyStatus::Analyzed ||
        uncertainty.analysisId.empty() || evidence.empty())
        return plan;

    std::map<std::pair<std::string, std::string>, FactorPriority, std::less<>>
        priorities;
    for (const auto& estimate : uncertainty.sensitivities) {
        if (estimate.status != SensitivityStatus::Estimated)
            continue;
        auto& priority =
            priorities[{estimate.caseId, estimate.parameterId}];
        priority.caseId = estimate.caseId;
        priority.parameterId = estimate.parameterId;
        priority.effect = std::max(priority.effect, estimate.sampledEffect);
    }
    for (const auto& flip : uncertainty.rankingFlips) {
        const auto found = priorities.find({flip.caseId, flip.parameterId});
        if (found != priorities.end())
            ++found->second.flips;
    }

    for (const auto& [key, priority] : priorities) {
        (void)key;
        for (const auto& item : evidence) {
            if (item.caseId != priority.caseId ||
                item.parameterId != priority.parameterId ||
                item.observability <= 0)
                continue;
            MeasurementRecommendation recommendation;
            recommendation.caseId = item.caseId;
            recommendation.parameterId = item.parameterId;
            recommendation.evidenceId = item.id;
            recommendation.evidenceVersion = item.version;
            recommendation.method = item.method;
            recommendation.scenario = item.scenario;
            recommendation.observable = item.observable;
            recommendation.inputRequirement = item.inputRequirement;
            recommendation.intendedUse = item.intendedUse;
            recommendation.sampledEffect = priority.effect;
            recommendation.rankingFlipCount = priority.flips;
            recommendation.cost.reset();
            recommendation.returnOnInvestment.reset();
            recommendation.validated = false;
            plan.recommendations.push_back(std::move(recommendation));
        }
    }
    std::sort(plan.recommendations.begin(), plan.recommendations.end(),
              [&](const auto& a, const auto& b) {
                  const auto score = [&](const auto& value) {
                      const auto found = std::find_if(
                          evidence.begin(), evidence.end(), [&](const auto& item) {
                              return item.id == value.evidenceId;
                          });
                      const double observability =
                          found == evidence.end() ? 0 : found->observability;
                      return std::pair{value.rankingFlipCount,
                                       value.sampledEffect.value_or(0) * observability};
                  };
                  const auto aScore = score(a), bScore = score(b);
                  if (aScore != bScore)
                      return aScore > bScore;
                  return std::tie(a.caseId, a.parameterId, a.evidenceId) <
                         std::tie(b.caseId, b.parameterId, b.evidenceId);
              });
    if (plan.recommendations.empty())
        return plan;

    std::set<std::string> bound;
    for (const auto& recommendation : plan.recommendations) {
        if (bound.insert(recommendation.evidenceId).second)
            plan.evidenceBindings.push_back(
                {recommendation.evidenceId, recommendation.evidenceVersion});
    }
    std::sort(plan.evidenceBindings.begin(), plan.evidenceBindings.end(),
              [](const auto& a, const auto& b) {
                  return std::tie(a.evidenceId, a.version) <
                         std::tie(b.evidenceId, b.version);
              });

    std::string canonical;
    text(canonical, prototypeMeasurementPlanSchema);
    text(canonical, uncertainty.analysisId);
    for (const auto& recommendation : plan.recommendations) {
        text(canonical, recommendation.caseId);
        text(canonical, recommendation.parameterId);
        text(canonical, recommendation.evidenceId);
        text(canonical, recommendation.evidenceVersion);
        text(canonical, recommendation.method);
        text(canonical, recommendation.scenario);
        text(canonical, recommendation.observable);
        text(canonical, recommendation.inputRequirement);
        text(canonical, recommendation.intendedUse);
        if (recommendation.sampledEffect)
            text(canonical, std::to_string(*recommendation.sampledEffect));
        text(canonical, std::to_string(recommendation.rankingFlipCount));
    }
    plan.planId = common::sha256(canonical);
    plan.status = MeasurementPlanStatus::Ready;
    return plan;
}

bool measurementPlanIsCurrent(
    const MeasurementPlan& plan,
    std::span<const MeasurementEvidence> evidence) {
    std::map<std::string, std::string, std::less<>> current;
    for (const auto& value : evidence)
        if (!current.emplace(value.id, value.version).second)
            return false;
    return std::all_of(
        plan.evidenceBindings.begin(), plan.evidenceBindings.end(),
        [&](const auto& binding) {
            const auto found = current.find(binding.evidenceId);
            return found != current.end() && found->second == binding.version;
        });
}

} // namespace vehicle::prototype
