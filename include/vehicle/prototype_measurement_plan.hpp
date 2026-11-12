#pragma once

#include "vehicle/prototype_uncertainty.hpp"

#include <cstddef>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

// REQ-038 traceable next-measurement planning. A recommendation is a proposed
// measurement, never a validated improvement or a financial return.
namespace vehicle::prototype {

inline constexpr std::string_view prototypeMeasurementPlanSchema =
    "prototype-measurement-plan-1";

enum class MeasurementPlanStatus { Ready,
                                   InsufficientEvidence };

struct MeasurementEvidence {
    std::string id;
    std::string caseId;
    std::string parameterId;
    std::string version;
    std::string method;
    std::string scenario;
    std::string observable;
    std::string inputRequirement;
    std::string intendedUse;
    double observability = 0;
};

struct MeasurementCost {
    double amount = 0;
    std::string currency;
};

struct MeasurementRecommendation {
    std::string caseId;
    std::string parameterId;
    std::string evidenceId;
    std::string evidenceVersion;
    std::string method;
    std::string scenario;
    std::string observable;
    std::string inputRequirement;
    std::string intendedUse;
    // This is the sampled sensitivity effect in the objective's unit. It is
    // not a monetary benefit.
    std::optional<double> sampledEffect;
    std::size_t rankingFlipCount = 0;
    std::optional<MeasurementCost> cost;
    // Monetary benefit is not provided by this contract, so ROI stays absent
    // even when a cost estimate is present.
    std::optional<double> returnOnInvestment;
    bool validated = false;
};

struct MeasurementEvidenceBinding {
    std::string evidenceId;
    std::string version;
};

struct MeasurementPlan {
    MeasurementPlanStatus status = MeasurementPlanStatus::InsufficientEvidence;
    std::string planId;
    std::string uncertaintyAnalysisId;
    std::vector<MeasurementRecommendation> recommendations;
    std::vector<MeasurementEvidenceBinding> evidenceBindings;
};

MeasurementPlan planMeasurements(
    const UncertaintyAnalysis& uncertainty,
    std::span<const MeasurementEvidence> evidence);

// A newer evidence version or removal of a bound evidence item invalidates
// the plan; callers regenerate rather than silently reusing its ranking.
bool measurementPlanIsCurrent(
    const MeasurementPlan& plan,
    std::span<const MeasurementEvidence> evidence);

} // namespace vehicle::prototype
