#include "vehicle/prototype_uncertainty.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace {
using namespace vehicle::prototype;

void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}

void near(double actual, double expected) {
    require(std::isfinite(actual) &&
                std::abs(actual - expected) <=
                    1e-10 * std::max({1.0, std::abs(actual), std::abs(expected)}),
            "linear sensitivity does not match the analytic oracle");
}

UncertaintyRequest rankingRequest() {
    UncertaintyRequest request;
    request.evaluationBudget = 6;
    request.seed = 27;
    request.factors = {{"case-a", "mass", "assumed", "mass-source", 1500, 1400, 1600}};
    request.objectives = {{"case-a", "lap_time", "s", TargetDirection::Minimize}};
    for (const auto& [id, draw, value] :
         {std::tuple{"low", "draw-low", 1400.0},
          std::tuple{"mid", "draw-mid", 1500.0},
          std::tuple{"high", "draw-high", 1600.0}}) {
        request.samples.push_back(
            {id, "case-a", "bounded-source", draw, "mass-source", {{"mass", value}}, true});
    }
    for (const auto& [sample, a, b] :
         {std::tuple{"low", 10.0, 11.0},
          std::tuple{"mid", 11.0, 11.0},
          std::tuple{"high", 13.0, 12.0}}) {
        request.observations.push_back(
            {"candidate-a", "case-a", "lap_time", sample, a, 0, true});
        request.observations.push_back(
            {"candidate-b", "case-a", "lap_time", sample, b, 0, true});
    }
    return request;
}

const SensitivityEstimate& estimate(const UncertaintyAnalysis& result,
                                    const std::string& candidate) {
    for (const auto& value : result.sensitivities)
        if (value.candidateId == candidate)
            return value;
    throw std::runtime_error("candidate sensitivity missing");
}

UncertaintyRequest oneFactor(double lower, double upper) {
    UncertaintyRequest request;
    request.evaluationBudget = 8;
    request.factors = {{"case", "parameter", "fixture", "group", 0, lower, upper}};
    request.objectives = {{"case", "objective", "unit", TargetDirection::Minimize}};
    return request;
}

void addPoint(UncertaintyRequest& request, std::string sample, std::string draw,
              double factor, double objective, double noise = 0,
              bool inDomain = true) {
    request.samples.push_back(
        {sample, "case", "same-source", std::move(draw), "group", {{"parameter", factor}}, inDomain});
    request.observations.push_back(
        {"candidate", "case", "objective", sample, objective, noise,
         inDomain});
}

void rankingFlip() {
    const auto request = rankingRequest();
    const auto result = analyzeUncertainty(request);
    require(result.status == UncertaintyStatus::Analyzed,
            "bounded ranking analysis is analyzed");
    require(result.evaluationCount == 6 && result.evaluationCount <= request.evaluationBudget,
            "every perturbation evaluation is charged");
    near(estimate(result, "candidate-a").slopePerUnit, 0.015);
    near(estimate(result, "candidate-b").slopePerUnit, 0.005);
    require(result.rankingFlips.size() == 1,
            "known candidate crossing produces one sampled ranking flip");
    const auto& flip = result.rankingFlips.front();
    require(flip.parameterId == "mass" && flip.caseId == "case-a",
            "ranking flip identifies the influencing parameter and original case");
    require(result.influencedParameters == std::vector<std::string>{"mass"},
            "influencing parameter remains explicit");
    require(!result.confidenceInterval,
            "bounded deterministic samples do not invent a confidence interval");

    const auto first = boundedUncertaintySamples(request.factors, 4, request.seed);
    const auto repeated = boundedUncertaintySamples(request.factors, 4, request.seed);
    require(first.size() == 4 && first.front().id == repeated.front().id &&
                first.back().id == repeated.back().id,
            "fixed seed makes bounded sampling deterministic");
    std::cout << "ranking_flip parameter=mass slopes=0.015,0.005 evaluations=6 ci=absent\n";
}

void correlatedSources() {
    auto duplicate = oneFactor(-1, 1);
    addPoint(duplicate, "low-a", "draw-1", -1, 10);
    addPoint(duplicate, "low-copy", "draw-1", -1, 10);
    addPoint(duplicate, "high", "draw-2", 1, 12);
    const auto duplicateResult = analyzeUncertainty(duplicate);
    const auto& duplicateEstimate = estimate(duplicateResult, "candidate");
    require(duplicateResult.duplicateEvaluations == 1 &&
                duplicateEstimate.independentSamples == 2,
            "same-source copies do not increase the independent sample count");
    require(duplicateResult.correlationGroups == 1,
            "correlated source family remains one correlation group");
    near(duplicateEstimate.slopePerUnit, 1);
    require(!duplicateResult.confidenceInterval,
            "correlation metadata alone cannot justify a confidence interval");

    auto zero = oneFactor(0, 0);
    addPoint(zero, "zero-a", "zero-1", 0, 10);
    addPoint(zero, "zero-b", "zero-2", 0, 11);
    const auto zeroResult = analyzeUncertainty(zero);
    require(estimate(zeroResult, "candidate").status ==
                SensitivityStatus::ZeroPerturbation,
            "zero perturbation is not estimable sensitivity");

    auto outside = oneFactor(-1, 1);
    addPoint(outside, "outside-a", "out-1", -1, 10, 0, false);
    addPoint(outside, "outside-b", "out-2", 1, 11, 0, false);
    const auto outsideResult = analyzeUncertainty(outside);
    const auto& outsideEstimate = estimate(outsideResult, "candidate");
    require(outsideEstimate.status == SensitivityStatus::OutOfDomain &&
                outsideEstimate.outOfDomainEvaluations == 2 &&
                outsideResult.outOfDomainEvaluations == 2,
            "out-of-domain samples are counted and never filled");

    auto noisy = oneFactor(-1, 1);
    addPoint(noisy, "noise-low", "noise-1", -1, 10, 1);
    addPoint(noisy, "noise-high", "noise-2", 1, 10.001, 1);
    const auto noisyResult = analyzeUncertainty(noisy);
    require(estimate(noisyResult, "candidate").status ==
                SensitivityStatus::NoiseDominated,
            "effect below numerical noise is not estimable");

    auto overBudget = duplicate;
    overBudget.evaluationBudget = 2;
    const auto overBudgetResult = analyzeUncertainty(overBudget);
    require(overBudgetResult.status == UncertaintyStatus::BudgetExceeded &&
                overBudgetResult.evaluationCount == 3,
            "all perturbation evaluations count toward the total budget");
    std::cout << "correlated_sources duplicates=1 independent=2 out_of_domain=2 "
                 "zero=not_estimable noise=not_estimable\n";
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "ranking_flip")
            rankingFlip();
        else if (name == "correlated_sources")
            correlatedSources();
        else
            return 2;
        std::cout << "prototype_uncertainty." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
