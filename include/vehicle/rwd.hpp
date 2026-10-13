#pragma once

// DES-003: forward fixed-gear algebra only, C++20/SI, no load application.
// World/body right-handed Z up, body X forward/Y left. Rear port is combined
// two-wheel propulsion/engine-braking torque about forward rotation (~body +Y).
// TransmissionInput is a named positive shaft axis, NOT a spatial body axis.
// No contact, friction brake, rolling resistance, inertia, clutch slip or shift.
#include "vehicle/fuel.hpp"

namespace vehicle::rwd {

enum class WheelSpeedCapability { ActualWithSlip,
                                  ExplicitNoSlipConstraint,
                                  Unknown,
                                  DisplayOnly };
enum class Direction { Drive,
                       Backdrive,
                       Zero };
enum class Port { TransmissionInput,
                  RearAxleCombined };

struct FixedGear {
    std::string label;
    fuel::Metadata source; // siUnits = "1"
};

struct WheelSpeedDeclaration {
    WheelSpeedCapability capability;
    fuel::Metadata source; // siUnits = "1"; declaration, not authentication
};

struct FixedRwdDefinition {
    std::string configurationId, applicableIdentity, modelVersion;
    fuel::SourcePolicy sourcePolicy;
    FixedGear gear;
    fuel::DeclaredScalar gearRatio, finalDriveRatio, driveEfficiency, backdriveEfficiency; // "1"
    WheelSpeedDeclaration wheelSpeed;
};

struct ShaftTorque {
    double torqueNm;
    fuel::Metadata source; // "N*m", TransmissionInput
};
struct RearTorque {
    double torqueNm;
    fuel::Metadata source; // "N*m", RearAxleCombined
};
using TorqueAuthority = std::variant<ShaftTorque, RearTorque>;

// There is deliberately no vehicle speed, radius, front speed or second port
// authority. Capability is frozen in the definition, never query-selectable.
struct MechanicalQuery {
    fuel::DeclaredScalar actualRearWheelOmegaRadS; // "rad/s", >= 0
    TorqueAuthority torque;
};

struct MechanicalEvaluation {
    // Full immutable configuration and detached original query retain each
    // mechanical source even when fuel is unavailable or the S0 point measured.
    std::shared_ptr<const FixedRwdDefinition> configuration;
    MechanicalQuery query;
    Direction direction;
    Port authority;
    double totalRatio, shaftOmegaRadS, shaftTorqueNm, rearTorqueNm;
    double frontTransmissionTorqueNm; // exactly zero, not all front forces
    double shaftPowerW, rearPowerW, inputPowerW, outputPowerW, lossPowerW;
    std::optional<double> inputEfficiency, reportedEfficiency; // absent for Zero
    fuel::ScientificValidation scientificValidation;
};

class FixedRwdModel {
  public:
    explicit FixedRwdModel(FixedRwdDefinition definition);
    MechanicalEvaluation resolve(const MechanicalQuery& query) const;
    const FixedRwdDefinition& definition() const noexcept { return *definition_; }

  private:
    std::shared_ptr<const FixedRwdDefinition> definition_;
    double totalRatio_;
};

struct FuelBridgeInput {
    MechanicalQuery mechanical;
    std::optional<double> timeS, temperatureK;
    std::optional<fuel::Mode> mode;       // never inferred from torque/power
    std::optional<fuel::Metadata> source; // "s;rad/s;N*m;K"
    std::optional<fuel::AccessoryInput> accessory;
    std::optional<fuel::DfcoControl> dfcoControl;
};

struct FuelBridgeEvaluation {
    MechanicalEvaluation mechanical;
    fuel::ExplicitOperatingPoint operatingPoint;
    fuel::FuelEvaluation fuel;
};

class RwdFuelBridge {
  public:
    // Owns copies of models backed by immutable frozen definitions; matching
    // applicable identities/policies, not matching configuration/version labels.
    RwdFuelBridge(FixedRwdModel mechanical, fuel::FuelModel fuel);
    // Pure re-resolution from the raw query; no accepted-state or ledger API.
    FuelBridgeEvaluation evaluate(const FuelBridgeInput& input) const;
    const FixedRwdModel& mechanicalModel() const noexcept { return mechanical_; }
    const fuel::FuelModel& fuelModel() const noexcept { return fuel_; }

  private:
    FixedRwdModel mechanical_;
    fuel::FuelModel fuel_;
};

} // namespace vehicle::rwd
