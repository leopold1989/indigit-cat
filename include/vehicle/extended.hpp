#pragma once

#include "vehicle/lateral.hpp"
#include "vehicle/model_identity.hpp"
#include "vehicle/simulation.hpp"
#include "vehicle/aero.hpp"
#include "vehicle/dynamic_fuel.hpp"
#include <array>
#include <optional>
#include <string>

namespace vehicle {

enum class RoadCondition { Dry,
                           Wet,
                           Snow,
                           Ice };
enum class ShiftPhase { Engaged,
                        TorqueCut };

inline constexpr const char* mappedCsvSchema = identity::mapped.csvSchema;
inline constexpr const char* mappedModelVersion = identity::mapped.version;
inline constexpr const char* mappedIntegrator = identity::mapped.integrator;

// Domain owns its frozen map by value; no file paths or mutable external aliases.
struct MappedAeroConfig {
    aero::AeroMap map;
    aero::LookupPolicy policy = aero::LookupPolicy::Scientific;
    double rideHeightM = 0; // Required explicitly by application assembly.
};
struct AeroKinematics {
    double lateralVelocityMps = 0;
    double headingRad = 0;
};
struct MappedAeroSample {
    double relativeX = 0, relativeY = 0, speedMps = 0, betaRad = 0;
    bool betaDefined = false; // numeric beta=0 is only an undefined placeholder
    double rideHeightM = 0;
    unsigned warnings = 0;
    aero::BodyWrench wrench;
};
struct MappedAeroStep {
    bool intervalDefined = false;
    bool lateralUnapplied = true;
    int unappliedReason = 2; // 0 active, 1 below 0.5 m/s, 2 t=0 (no interval)
    AeroKinematics longitudinalHold;
    MappedAeroSample holdEndpoint;
    double appliedY = 0, appliedMz = 0; // actual constant RK4 interval input
    unsigned warnings = 0;              // accepted DP5 stages + endpoint/publication, not retries
};
void validateMappedAero(const MappedAeroConfig& config);
// Pure evaluation of a previously validated config. ExtendedExperiment always
// validates before even the zero-air initial sample; application checks sources.
MappedAeroSample evaluateMappedAero(const MappedAeroConfig& config, double vx,
                                    AeroKinematics kinematics, double windMps,
                                    double crossWindMps, double densityKgM3);

// Explicitly selected, original G80-inspired assumed combustion demo;
// not BMW specification, manufacturer ratios or calibration. EV remains RWD.
struct ExtendedConfig {
    Config base{Powertrain::Combustion};
    RoadCondition road = RoadCondition::Dry;
    double payloadKg = 0;
    double ambientTemperatureK = 293.15;
    double roadTemperatureK = 293.15;
    double altitudeM = 0;
    double tirePressurePa = 240000;
    double accessoryPowerW = 1000;
    double roofDragAreaM2 = 0;
    double initialEngineTemperatureK = 313.15;
    double initialTireTemperatureK = 293.15;
    double tireHeatCapacityJPerK = 18000;
    double engineHeatCapacityJPerK = 85000;
    double tireGripOptimalTemperatureK = 333.15;
    double engineDerateTemperatureK = 383.15;
    double wheelInertiaKgM2 = 2.4; // Each axle group, both wheels.
    double tireStiffnessN = 70000; // Each axle group.
    double slipRegularizationMps = 1;
    double turboRiseTimeS = 0.7;
    double turboFallTimeS = 0.3;
    double shiftDurationS = 0.18;
    double finalDriveRatio = 3.46;
    // Assumed chassis geometry for quasi-static longitudinal load transfer.
    // frontStaticLoadFraction is the static front share of weight (0.5 keeps the
    // legacy symmetric split); cgHeight/wheelbase set the transfer sensitivity.
    // These are display/dynamics assumptions, NOT measured chassis parameters.
    double wheelbaseM = 2.85;
    double cgHeightM = 0.50;
    double frontStaticLoadFraction = 0.50;
    // Assumed geometry for quasi-static LATERAL load transfer (W1 D3). Splits
    // each aggregated axle load into left/right wheel loads for diagnostics and
    // domain checks only; the aggregated axle grip budget is unchanged.
    double frontTrackM = 1.60;
    double rearTrackM = 1.60;
    double frontRollStiffnessFraction = 0.50;
    // Linear lateral bicycle layer (B2). Coupled at accepted public steps with
    // the current longitudinal speed; NOT part of the DP5 continuous states.
    // massKg in lateralAssumed is replaced by the configured total mass.
    double steerAngleRad = 0;         // front road-wheel steer, +left
    double crossWindMps = 0;          // crosswind along body +Y, +left
    double crossWindDragAreaM2 = 1.6; // assumed lateral drag area for side force
    vehicle::lateral::Parameters lateralAssumed{};
    // Memoryless fixed ideal split, NOT a physical center differential.
    // The same front fraction distributes drive and passive engine drag.
    double frontDriveTorqueFraction = 0.35;
    std::array<double, 8> gearRatios{4.8, 3.1, 2.2, 1.7, 1.3, 1.0, 0.82, 0.68};
    std::optional<MappedAeroConfig> mappedAero; // explicit opt-in; defaults absent
};

struct AxleSnapshot {
    double wheelSpeedRadS = 0;
    double wheelAngleRad = 0;
    double longitudinalForceN = 0;
    double normalForceN = 0;
    // Quasi-static left/right wheel loads (+road normal n, N); sum is axle N.
    double leftNormalForceN = 0;
    double rightNormalForceN = 0;
    double slipRatio = 0;
    double slipVelocityMps = 0;
    double slipPowerW = 0;
    double tireTemperatureK = 293.15;
    double effectiveFriction = 0;
    // Aggregate two-wheel axle torques, N*m; positive drive follows forward
    // wheel rotation (about body +Y). Positive engine drag is subtracted once.
    // Spatial contact/application coordinates remain unresolved.
    double driveTorqueNm = 0;
    double engineBrakeTorqueNm = 0;
    double brakeTorqueNm = 0;
    double rollingTorqueNm = 0;
    double tireHeatInputW = 0;
    double tireCoolingW = 0;
};

struct ExtendedSnapshot {
    DynamicFuelSnapshot fuel = FuelNotSelected{};
    bool engineThermalAndBoostSupported = true; // false for fixed-map-temperature Stage A
    // Common motion channel. drive/brake/rolling forces are torque/R equivalents,
    // NOT contact forces. Actual tire forces live in axles; source power is
    // sum(axle drive torque*axle wheel speed), and the residual includes wheel K.
    // motion.shaftSpeedRadS is gearing times the split-weighted wheel speed,
    // NOT the idle floor used only by the assumed engine envelope/heat source.
    Snapshot motion;
    std::array<AxleSnapshot, 2> axles;
    double relativeAirSpeedMps = 0;
    double airDensityKgM3 = 0;
    int gear = 1;
    bool gearIndexApplicable = true; // dynamic fixed gear uses its frozen label, not this demo index
    ShiftPhase shiftPhase = ShiftPhase::Engaged;
    double boostFraction = 0;
    double engineTemperatureK = 313.15;
    double engineHeatInputW = 0; // Assumed external heat source, NOT fuel chemistry.
    double engineCoolingW = 0;
    double engineTorqueFactor = 1;
    double sourcePowerW = 0; // Delivered wheel drive power, not fuel/battery power.
    double driveTorqueNm = 0;
    double engineBrakeTorqueNm = 0;
    double frontDriveTorqueFraction = 0;
    double slipEnergyJ = 0;
    double brakeEnergyJ = 0;
    double rollingEnergyJ = 0;
    double engineBrakeEnergyJ = 0;
    double aeroWorkJ = 0;
    double sourceWorkJ = 0;
    double wheelKineticEnergyJ = 0;
    double mechanicalEnergyResidualJ = 0;
    double tireHeatInputJ = 0;
    double tireCoolingJ = 0;
    double engineHeatInputJ = 0;
    double engineCoolingJ = 0;
    double thermalEnergyResidualJ = 0;
    double domainReactionN = 0; // Explicit forward-only domain support.
    // Lateral bicycle-layer outputs (B2): integrated at accepted public steps.
    double lateralVelocityMps = 0; // body-frame v_y
    double yawRateRadS = 0;        // r, +CCW
    // Body +Y, m/s2: endpoint tire forces plus the completed RK4 interval's
    // actual CG input, divided by total mass. Zero at t0 or below the speed floor.
    double lateralAccelerationMps2 = 0;
    double pathRadiusM = 0;      // signed v/r; 0 = straight (infinite)
    double headingRad = 0;       // integrated yaw, world CCW
    double lateralPositionM = 0; // world Y of the CG (road stays straight)
    double worldXPositionM = 0;  // world X of the CG (display path; != arc length)
    double steerAngleRad = 0;
    std::size_t internalSubsteps = 0;
    MappedAeroSample mappedAero;
    MappedAeroStep mappedAeroStep;
};

struct WheelNormalLoads {
    double leftN = 0;
    double rightN = 0;
};
// Pure quasi-static lateral split. ayMps2 is body +Y (left) acceleration; a
// left turn (ay > 0) moves load to the right wheels. Delta_i = m*ay*h*phi_i/t_i,
// F_L = F_axle/2 - Delta_i, F_R = F_axle/2 + Delta_i. No sign/domain check here.
std::array<WheelNormalLoads, 2> quasiStaticWheelLoads(const ExtendedConfig& config,
                                                      const std::array<double, 2>& axleNormalForcesN,
                                                      double ayMps2);

ExtendedConfig assumedExtendedDemo(Powertrain powertrain = Powertrain::Combustion);

class ExtendedExperiment {
  public:
    explicit ExtendedExperiment(ExtendedConfig config);
    explicit ExtendedExperiment(DynamicFuelConfig config);
    const ExtendedConfig& config() const;
    const DynamicFuelConfig& dynamicConfig() const;
    ExtendedSnapshot snapshot() const;
    void start();
    void pause();
    void reset();
    void step();
    void advance(std::size_t steps);

  private:
    template <class C>
    void resetPolicy(const C&);
    template <class C>
    void stepPolicy(const C&);
    std::optional<ExtendedConfig> config_;
    std::shared_ptr<const DynamicFuelConfig> dynamic_;
    std::optional<rwd::RwdFuelBridge> bridge_;
    DynamicNumericalBound bound_{};
    ExtendedSnapshot current_;
    std::size_t acceptedSteps_ = 0;
    double shiftRemainingS_ = 0;
    double gearDwellS_ = 0;
    vehicle::lateral::State lateralState_{};
    double headingRad_ = 0;
    double lateralPositionM_ = 0;
    double worldXPositionM_ = 0;
};

} // namespace vehicle
