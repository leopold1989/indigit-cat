#include "vehicle/prototype_validation_gate.hpp"

#include <iostream>
#include <stdexcept>
#include <string>

namespace {

void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}

vehicle::prototype::HoldoutCandidate measuredCandidate(
    vehicle::prototype::DatasetRole role,
    vehicle::prototype::HoldoutPresentation presentation,
    std::string datasetId,
    double vehicleErrorFraction) {
    vehicle::prototype::HoldoutCandidate result;
    result.declaredRole = role;
    result.presentation = presentation;
    result.datasetId = std::move(datasetId);
    result.vehicleIdentityId = "bmw-330i-2024-rwd";
    result.sourceFamilyId = "track-family-7";
    result.originalTestId = "run-3";
    result.measurementResponsibleSourceId = "authorized-test-laboratory";
    result.instrumentId = "instrument-1";
    result.conditionId = "condition-1";
    result.synchronizationId = "sync-1";
    result.uncertaintyReportId = "uncertainty-1";
    result.methodVersion = "method-1";
    result.vehicleErrorFraction = vehicleErrorFraction;
    return result;
}

void rejectFakeHoldout() {
    const auto calibrationPresentedAsHoldout =
        measuredCandidate(vehicle::prototype::DatasetRole::Calibration,
                          vehicle::prototype::HoldoutPresentation::PresentedAsMeasuredHoldout,
                          "calibration-set-1",
                          0.04);
    const auto result = vehicle::prototype::evaluateMeasuredHoldout(
        calibrationPresentedAsHoldout);
    require(result.status == vehicle::prototype::HoldoutGateStatus::Rejected &&
                result.scientificAcceptance ==
                    vehicle::prototype::ScientificAcceptance::Blocked,
            "calibration data presented as holdout must be rejected");
    require(!result.validationCommitted,
            "fake holdout cannot commit validation");
    require(!result.reason.empty(), "fake holdout must retain a diagnostic");
    const auto syntheticPresentedAsHoldout =
        measuredCandidate(vehicle::prototype::DatasetRole::Synthetic,
                          vehicle::prototype::HoldoutPresentation::PresentedAsMeasuredHoldout,
                          "synthetic-set-1",
                          0.01);
    const auto syntheticResult = vehicle::prototype::evaluateMeasuredHoldout(
        syntheticPresentedAsHoldout);
    require(syntheticResult.status ==
                    vehicle::prototype::HoldoutGateStatus::Rejected &&
                !syntheticResult.validationCommitted,
            "synthetic data presented as holdout must be rejected");
    std::cout << "reject_fake_holdout passed\n";
}

void retainOverThreshold() {
    const auto overThreshold = measuredCandidate(
        vehicle::prototype::DatasetRole::MeasuredVehicle,
        vehicle::prototype::HoldoutPresentation::PresentedAsMeasuredHoldout,
        "measured-holdout-1",
        0.0501);
    const auto result =
        vehicle::prototype::evaluateMeasuredHoldout(overThreshold);
    require(vehicle::prototype::vehicleErrorFractionGate == 0.05,
            "the frozen vehicle error gate must remain 0.05");
    require(result.status == vehicle::prototype::HoldoutGateStatus::Failed &&
                result.scientificAcceptance ==
                    vehicle::prototype::ScientificAcceptance::Failed,
            "over-threshold vehicle error must retain failure");
    require(!result.validationCommitted,
            "a failed comparison cannot commit validation");
    std::cout << "retain_over_threshold passed\n";
}

void missingHoldoutBlocked() {
    const auto result =
        vehicle::prototype::evaluateMeasuredHoldout(std::nullopt);
    require(result.status == vehicle::prototype::HoldoutGateStatus::Blocked &&
                result.scientificAcceptance ==
                    vehicle::prototype::ScientificAcceptance::Blocked,
            "missing measured holdout must remain blocked");
    require(!result.validationCommitted,
            "missing holdout cannot commit validation");
    require(result.reason.find("no measured vehicle holdout") !=
                std::string::npos,
            "missing holdout must name the missing input");
    std::cout << "missing_holdout_blocked passed\n";
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "reject_fake_holdout")
            rejectFakeHoldout();
        else if (name == "retain_over_threshold")
            retainOverThreshold();
        else if (name == "missing_holdout_blocked")
            missingHoldoutBlocked();
        else
            return 2;
        std::cout << "prototype_validation." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
