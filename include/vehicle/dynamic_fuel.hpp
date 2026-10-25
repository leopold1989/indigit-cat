#pragma once

#include "vehicle/lateral.hpp"
#include "vehicle/model_identity.hpp"
#include "vehicle/rwd.hpp"
#include <array>

namespace vehicle {

inline constexpr const char* dynamicFuelModelVersion = identity::dynamic.version;

// No demo defaults. Groups are expanded in DYNAMIC_FUEL_MODEL.md; each group
// source declares all its SI units and applies to every explicitly supplied field.
struct DynamicMotion {
    double massKg, wheelRadiusM, dragAreaM2, rollingCoefficient, frictionCoefficient;
    double durationS, stepS, throttle, brake, windMps;
};
struct DynamicLateralParameters {
    double massKg, yawInertiaKgM2, frontAxleToCgM, rearAxleToCgM;
    double frontCorneringStiffnessNPerRad, rearCorneringStiffnessNPerRad;
    lateral::Parameters parameters() const {
        return {massKg, yawInertiaKgM2, frontAxleToCgM, rearAxleToCgM,
                frontCorneringStiffnessNPerRad, rearCorneringStiffnessNPerRad};
    }
};
struct DynamicChassis {
    DynamicMotion base;
    double ambientTemperatureK, roadTemperatureK, altitudeM, tirePressurePa;
    double tireHeatCapacityJPerK, tireGripOptimalTemperatureK;
    double wheelInertiaKgM2, tireStiffnessN, slipRegularizationMps;
    double wheelbaseM, cgHeightM, frontStaticLoadFraction;
    double frontTrackM, rearTrackM, frontRollStiffnessFraction;
    double steerAngleRad, crossWindMps, crossWindDragAreaM2;
    DynamicLateralParameters lateralAssumed; // no lateral demo defaults either
    fuel::Metadata source;                   // units listed in model document
};
struct DynamicInitial {
    double positionM, speedMps, frontOmegaRadS, rearOmegaRadS;
    double frontAngleRad, rearAngleRad, frontTemperatureK, rearTemperatureK;
    double engineMapTemperatureK, headingRad, worldXM, worldYM;
    lateral::State lateral;
    fuel::Metadata source;
};
struct NetMechanicalMap {
    std::vector<double> speedAxisRadS, controlAxis, torqueNm; // [speed][control]
    fuel::Range temperatureK;
    fuel::MapStation station;
    fuel::Metadata source; // "rad/s;1;N*m;K"
};
struct DynamicNumerics {
    fuel::Range speedMps, frontOmegaRadS, rearOmegaRadS, tireTemperatureK;
    // Feedback coordinates (v, WF, WR, TF, TR), SI scales, not tolerances.
    std::array<double, 5> scales;
    double maxInternalStepS, fuelAtolKg, workAtolJ, relativeTolerance;
    bool captureStageAudit;
    fuel::Metadata source;
};
struct DynamicFuelConfig {
    std::string configurationId, applicableIdentity;
    fuel::SourcePolicy sourcePolicy;
    DynamicChassis chassis;
    DynamicInitial initial;
    rwd::FixedRwdDefinition transmission;
    NetMechanicalMap mechanicalMap;
    fuel::FuelModelDefinition fuelModel;
    fuel::AccessoryInput accessory;
    fuel::InitialFuel inventory;
    fuel::Mode mode;
    std::optional<fuel::DfcoControl> dfcoControl;
    DynamicNumerics numerics;
};

struct DynamicNumericalBound {
    std::array<double, 5> weightedRowSums;
    double LPerS, maxStepS, minimumAxleLoadN;
};

inline const identity::Contract& dynamicContract(const DynamicFuelConfig& c) {
    return c.fuelModel.directRate ? identity::dynamicRate : identity::dynamic;
}
inline const char* dynamicIntegrationIdentity(const DynamicFuelConfig& c) {
    return c.fuelModel.directRate ? identity::dynamicRateIntegration : identity::dynamicIntegration;
}
// Validates frozen compact domain; does not clamp or widen a map.
DynamicNumericalBound validateDynamicFuel(const DynamicFuelConfig&);
// Pure lookup of a previously validated frozen map, used by the shared policy.
// Public experiments always validate the complete definition before evaluation.
double evaluateNetMechanicalMap(const NetMechanicalMap&, double omega, double control, double temperature);

struct FuelNotSelected {};
enum class DynamicCoverage { NotStarted,
                             CompleteStageQuadrature };
struct DynamicStageSample {
    double timeS, speedMps, rearOmegaRadS, fuelRateKgS;
    std::array<double, 6> derivatives; // kg/s, then W: accessory, loss, Ps, Pe, Pr
};
struct DynamicStageAudit {
    double beginS, hS, error;
    bool accepted;
    std::array<DynamicStageSample, 7> stages;
    std::array<double, 6> fifthIncrement, fourthIncrement;
};
struct DynamicFuelAvailable {
    const char* modelVersion() const { return dynamicContract(*configuration).version; }
    const char* integrationIdentity() const { return dynamicIntegrationIdentity(*configuration); }
    static constexpr bool fixedVehicleMass = true;
    static constexpr bool chemicalEnergyClosureSupported = false;
    static constexpr fuel::ScientificValidation scientificValidation = fuel::ScientificValidation::Unvalidated;
    rwd::FuelBridgeEvaluation endpoint;
    double initialFuelKg, remainingFuelKg, consumedFuelKg;
    double accessoryEnergyJ, transmissionLossJ, shaftWorkJ, engineWorkJ, rearNetWorkJ;
    double intervalBeginS, intervalEndS;
    std::uint64_t generation, rejectedTrials, stageEvaluations;
    double minimumInternalStepS;
    DynamicCoverage coverage;
    DynamicNumericalBound bound;
    std::shared_ptr<const DynamicFuelConfig> configuration;
    std::vector<DynamicStageAudit> audit; // last public interval, if explicitly requested
    // Parameter-dependent numerical output, not a measured operating-point claim.
};
using DynamicFuelSnapshot =
    std::variant<FuelNotSelected, std::shared_ptr<const DynamicFuelAvailable>, fuel::UnavailableFuel>;

} // namespace vehicle
