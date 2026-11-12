#include "vehicle/prototype_validation_gate.hpp"

#include <cmath>
#include <string_view>
#include <utility>

namespace vehicle::prototype {
namespace {

bool hasVisibleBytes(std::string_view value) {
    return value.find_first_not_of(" \t\r\n") != std::string_view::npos;
}

HoldoutGateResult makeResult(HoldoutGateStatus status,
                             ScientificAcceptance acceptance,
                             std::string reason) {
    return {status, acceptance, false, std::move(reason)};
}

bool isMissingTraceabilityField(const HoldoutCandidate& candidate) {
    return !hasVisibleBytes(candidate.datasetId) ||
           !hasVisibleBytes(candidate.vehicleIdentityId) ||
           !hasVisibleBytes(candidate.sourceFamilyId) ||
           !hasVisibleBytes(candidate.originalTestId) ||
           !hasVisibleBytes(candidate.measurementResponsibleSourceId) ||
           !hasVisibleBytes(candidate.instrumentId) ||
           !hasVisibleBytes(candidate.conditionId) ||
           !hasVisibleBytes(candidate.synchronizationId) ||
           !hasVisibleBytes(candidate.uncertaintyReportId) ||
           !hasVisibleBytes(candidate.methodVersion);
}

} // namespace

HoldoutGateResult evaluateMeasuredHoldout(
    const std::optional<HoldoutCandidate>& candidate) {
    if (!candidate ||
        candidate->presentation == HoldoutPresentation::NotPresented) {
        return makeResult(HoldoutGateStatus::Blocked,
                          ScientificAcceptance::Blocked,
                          "no measured vehicle holdout was supplied");
    }
    if (candidate->declaredRole != DatasetRole::MeasuredVehicle) {
        return makeResult(HoldoutGateStatus::Rejected,
                          ScientificAcceptance::Blocked,
                          "calibration or synthetic data cannot be presented as a "
                          "measured vehicle holdout");
    }
    if (isMissingTraceabilityField(*candidate)) {
        return makeResult(HoldoutGateStatus::Blocked,
                          ScientificAcceptance::Blocked,
                          "measured holdout identity, instrument, condition, "
                          "synchronization, uncertainty, method, or responsible "
                          "source is missing");
    }
    if (!candidate->vehicleErrorFraction) {
        return makeResult(HoldoutGateStatus::Blocked,
                          ScientificAcceptance::Blocked,
                          "measured holdout vehicle error fraction is missing");
    }
    if (!std::isfinite(*candidate->vehicleErrorFraction)) {
        return makeResult(HoldoutGateStatus::Blocked,
                          ScientificAcceptance::Blocked,
                          "measured holdout vehicle error fraction is not finite");
    }
    if (*candidate->vehicleErrorFraction > vehicleErrorFractionGate) {
        return makeResult(HoldoutGateStatus::Failed,
                          ScientificAcceptance::Failed,
                          "measured holdout vehicle error fraction exceeds the "
                          "frozen 0.05 gate");
    }
    return makeResult(HoldoutGateStatus::CandidateReadyForReview,
                      ScientificAcceptance::PendingIndependentReview,
                      "measured holdout is ready for independent evidence review");
}

} // namespace vehicle::prototype
