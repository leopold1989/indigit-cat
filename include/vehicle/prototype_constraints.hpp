#pragma once
#include "vehicle/prototype_catalog.hpp"
#include <span>

// REQ-038.4 / DES-062:319. Pure assessments; no force application or solver IO.
namespace vehicle::prototype {
enum class ConstraintState { Pass,
                             Fail,
                             Unknown,
                             Inapplicable };
enum class ConstraintExecution { Complete,
                                 InvalidConfiguration,
                                 Unsupported,
                                 Failed,
                                 Cancelled,
                                 Partial };
enum class ConstraintIssue { None,
                             MissingInput,
                             InvalidInput,
                             InvalidUnits,
                             MissingSource,
                             ScenarioMismatch,
                             UnsupportedDomain,
                             ComputationFailed };
enum class TargetDirection { Minimize,
                             Maximize };
enum class TargetComparison { AtMost,
                              AtLeast,
                              InclusiveRange };
enum class ConstraintFeasibility { Excluded,
                                   Undetermined,
                                   NotExcluded,
                                   Feasible };
struct ConstraintResult {
    std::string id;
    ConstraintState state = ConstraintState::Unknown;
    ConstraintExecution execution = ConstraintExecution::Complete;
    ConstraintIssue issue = ConstraintIssue::None;
    std::string diagnostic;
    bool required = true, necessaryOnly = false;
    std::optional<double> actual, limit;
};
struct MetricTarget {
    std::string metric, unit, scenarioId, statistic, requirementReference;
    std::optional<TargetDirection> direction;
    std::optional<TargetComparison> comparison;
    component::Parameter<double> threshold; // Assumed user target, never OEM data.
    std::optional<double> upper;            // Only InclusiveRange; same source/domain.
    bool required = true;
    std::optional<CatalogPrice> costBasis; // Currency/year/basis; no FX or inflation.
};
struct MetricObservation {
    std::string metric, unit, scenarioId, statistic;
    component::Parameter<double> value;
    ConstraintExecution execution = ConstraintExecution::Complete;
    std::string diagnostic;
    // Both must be nonblank to establish optional inapplicability.
    std::string inapplicableBasis, inapplicableReason;
    std::optional<CatalogPrice> costBasis;
};
ConstraintResult evaluateTarget(const MetricTarget& target, const MetricObservation& observation);
ConstraintFeasibility assessConstraints(std::span<const ConstraintResult> results);

enum class ResistanceCoverage { NonnegativeAdditionalLosses,
                                Complete };
struct FlatAccelerationScenario {
    std::string id;
    // Explicit constant mass, straight/forward, inertial B=X tangent/Z normal,
    // no lift/normal acceleration, no assisting forces, no rotation energy.
    // resistanceN is a known nonnegative opposing resultant at the COM.
    std::string assumptions;
    CatalogParameter massKg, initialSpeedMps, accelerationMps2, durationS;
    CatalogParameter gradeRiseRun, windMps, resistanceN;
    std::optional<ResistanceCoverage> resistanceCoverage;
};
enum class TangentEffort { Propulsion,
                           Braking };
struct AdhesionAssumptions {
    // Prescribed loads maintained over the interval, NOT inferred from Mg/4.
    // Coulomb isotropic contact cap, B/contact patches FL/FR/RL/RR, N, owned
    // once by road/tire. Lateral demands reduce available longitudinal force.
    std::string loadBasis;
    std::optional<std::array<bool, 4>> activeContacts;
    std::array<CatalogParameter, 4> normalLoadsN, friction, lateralForcesN;
};
struct WheelCapacity {
    std::optional<TangentEffort> effort;
    // Guaranteed wheel-translational capacity over the entire scenario, not
    // catalog nameplate shaft/DC power or stored battery/fuel energy.
    CatalogParameter tangentForceN, peakPowerW, deliveredEnergyJ;
    std::optional<AdhesionAssumptions> adhesion;
};
struct AnalyticDemand {
    double finalSpeedMps, distanceM, tangentForceN;
    double initialPowerW, finalPowerW, peakSupplyW, peakAbsorptionW;
    double deltaKJ, deltaUJ, knownLossJ, wheelWorkJ;
    std::optional<double> averagePowerW; // Undefined for a zero-duration snapshot.
};
struct NecessaryAssessment {
    ConstraintExecution execution = ConstraintExecution::Complete;
    ConstraintIssue issue = ConstraintIssue::None;
    std::string diagnostic;
    std::optional<AnalyticDemand> demand;
    std::array<ConstraintResult, 4> constraints;
};
// Newton: F=Ma+R [N]; P(t)=F*v(t) [W], extrema at endpoints;
// work=deltaK+deltaU+R*s [J], deltaU=0 in the admitted flat-road domain.
// Supply permits nonnegative additional losses; absorption requires complete
// resistance accounting. A passed lower
// bound means only NotExcluded, never sufficient dynamic feasibility.
// Braking uses declared absorption capacity, never implies electrical recovery.
// Nonzero grade/wind, reversal or undeclared assumptions are unsupported.
NecessaryAssessment evaluateNecessary(const FlatAccelerationScenario& scenario, const WheelCapacity& capacity);
} // namespace vehicle::prototype
