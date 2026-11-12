#pragma once

#include <optional>
#include <string>
#include <string_view>

namespace vehicle::prototype {

// REQ-038.26 requires a same-identity independent measured holdout. Source
// role and presentation are separate because a calibration or synthetic set
// can be mislabeled, but cannot become vehicle validation evidence.
enum class DatasetRole {
    Calibration,
    Synthetic,
    MeasuredVehicle,
};

enum class HoldoutPresentation {
    NotPresented,
    PresentedAsMeasuredHoldout,
};

inline constexpr double vehicleErrorFractionGate = 0.05;

struct HoldoutCandidate {
    DatasetRole declaredRole = DatasetRole::Synthetic;
    HoldoutPresentation presentation = HoldoutPresentation::NotPresented;
    std::string datasetId;
    std::string vehicleIdentityId;
    std::string sourceFamilyId;
    std::string originalTestId;
    std::string measurementResponsibleSourceId;
    std::string instrumentId;
    std::string conditionId;
    std::string synchronizationId;
    std::string uncertaintyReportId;
    std::string methodVersion;
    std::optional<double> vehicleErrorFraction;
};

enum class HoldoutGateStatus {
    Rejected,
    Failed,
    Blocked,
    CandidateReadyForReview,
};

enum class ScientificAcceptance {
    Blocked,
    Failed,
    PendingIndependentReview,
};

struct HoldoutGateResult {
    HoldoutGateStatus status = HoldoutGateStatus::Blocked;
    ScientificAcceptance scientificAcceptance = ScientificAcceptance::Blocked;
    bool validationCommitted = false;
    std::string reason;
};

// Engineering admission gate only. It can reject or retain a failure, but it
// does not certify vehicle validation or provide independent scientific
// acceptance.
[[nodiscard]] HoldoutGateResult evaluateMeasuredHoldout(
    const std::optional<HoldoutCandidate>& candidate);

} // namespace vehicle::prototype
