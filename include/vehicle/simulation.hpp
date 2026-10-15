#pragma once

#include <cstddef>

namespace vehicle {

enum class Powertrain { Combustion,
                        Electric };
enum class RunStatus { Ready,
                       Running,
                       Paused,
                       Completed,
                       Failed };

// M0 demonstration only: every default and internal powertrain constant has
// provenance "assumed", validation status "unvalidated", and no manufacturer
// attribution. User-supplied values remain exploratory inputs, not calibrated
// vehicle data. This API does not replace an experiment provenance manifest.
struct Config {
    Powertrain powertrain = Powertrain::Electric;
    double massKg = 1600.0;
    double wheelRadiusM = 0.32;
    double dragAreaM2 = 0.65;
    double rollingCoefficient = 0.012;
    double frictionCoefficient = 0.9;
    double airDensityKgM3 = 1.225;
    double initialSpeedMps = 0.0;
    double durationS = 60.0;
    double stepS = 0.001;
    double throttle = 0.65;
    double brake = 0.0;
    double windMps = 0.0;   // Air velocity along road +t; positive is tailwind.
    double roadGrade = 0.0; // Assumed constant rise/run, [-0.30,+0.30], DES-011.
};

// Value snapshot: mutating a returned copy cannot change the solver.
// SI, right-handed world Z-up, body X along road tangent t, Y left, Z normal n.
// position/speed/acceleration are road arc length and tangent components;
// at grade=0 these retain the original world +X meaning. DES-011 constant plane
// supplies geometric pitch only. This legacy 1DOF reduction has no suspension,
// tire slip, rotational inertia, or resolved contact application points.
// Longitudinal forces are signed aggregate +t loads; support is +n, gravity is
// always world -Z. Drive/brake act at the aggregate road contact, aero/weight at the
// lumped mass; all moment arms are suppressed by this reduction.
struct Snapshot {
    double timeS = 0.0;
    double positionM = 0.0;
    double speedMps = 0.0;
    double accelerationMps2 = 0.0;
    double driveForceN = 0.0;
    double brakeForceN = 0.0;   // <= 0, actual holding force at rest.
    double aeroForceN = 0.0;    // -rho*CdA*(v-w)*abs(v-w)/2; can be positive.
    double rollingForceN = 0.0; // <= 0, static hold limited at rest.
    double normalForceN = 0.0;  // +m*g*cos(theta), road +n, aggregate support.
    double gravityForceN = 0.0; // World Z component -m*g, same gravity as Fg_t.
    double shaftSpeedRadS = 0.0;
    double shaftTorqueNm = 0.0;     // Delivered drive torque after traction cap.
    double wheelAngleRad = 0.0;     // position/radius, positive about +Y.
    double mechanicalPowerW = 0.0;  // T*omega = driveForce*speed.
    double kineticEnergyJ = 0.0;    // Translational only: m*v*v/2.
    double workJ = 0.0;             // Accepted drive work + positive aerodynamic work.
    double dissipatedEnergyJ = 0.0; // Brake + rolling + negative aero work.
    double energyResidualJ = 0.0;   // K-K_initial+U-work+dissipation.
    double roadGrade = 0.0;
    double roadAngleRad = 0.0;
    double worldXPositionM = 0.0;
    double worldZPositionM = 0.0;
    double gravityAlongRoadForceN = 0.0; // At CG, +t, N; gravity applied once.
    double potentialEnergyJ = 0.0;       // m*g*deltaHeight; initial CG reference.
    double domainReactionN = 0.0;        // +t forward-only domain support, zero work.
    RunStatus status = RunStatus::Ready;
};

// Single-owner, synchronous kernel shared by presentation/headless callers.
// No internal threading: callers must serialize all access to one Experiment.
//
// Model assumptions (not a gearbox, fuel, battery, or efficiency model):
// g=9.80665 m/s^2; ideal fixed ratio and massless rolling wheels.
// EV: ratio 9, 260 Nm constant torque, 90 kW power cap; throttle scales
// min(260,90000/omega). ICE: ratio 10; linear full-throttle lookup at
// rpm {800,1500,2500,4000,5500,6500} / Nm {110,160,210,220,175,0}.
// ICE lookup clamps below idle, cuts torque at/above 6500 rpm, but the
// reported shaft speed is always the kinematic wheel speed times ratio.
// This is an assumed launch/idle simplification, not a simulated clutch.
// No engine braking, gear changes, regeneration, efficiency, fuel, or SOC.
//
// Brake has priority: reserve brake*mu*N, cap drive to the remaining
// traction budget. At rest brake/rolling only oppose available forward force.
// A unilateral v>=0 constraint holds against negative net force at rest;
// domainReactionN explicitly records its +t reaction with zero actual work.
// This is a forward domain boundary, not rollback or a parking-brake model.
//
// Fixed time grid, shortened final step, scalar implicit midpoint with a
// bracketed solve; stopping is split at the midpoint-defined zero-speed event.
// Work uses each accepted segment's midpoint loads times displacement.
// Outputs are freshly evaluated at the endpoint, not stale midpoint loads.
// Configuration is frozen. durationS <= 3600 is an explicit demo run bound.
//
// Lifecycle:
// construction/reset -> Ready; start: Ready/Paused -> Running;
// pause: Running -> Paused; step: Ready -> Paused, Paused stays Paused,
// Running stays Running; any accepted terminal step -> Completed.
// Completed start/pause/step/advance are no-ops until reset.
// Failed retains the last accepted snapshot (with status Failed); only reset
// is allowed. Invalid configuration throws invalid_argument. Numerical/model
// failure throws runtime_error; use in Failed throws logic_error. Diagnostics
// contain subsystem and simulation time. Completed means integration only,
// never recorded-data completion or scientific validation.
class Experiment {
  public:
    explicit Experiment(Config config);

    const Config& config() const;
    Snapshot snapshot() const;
    void start();
    void pause();
    void reset();
    void step();
    void advance(std::size_t steps);

  private:
    Config config_;
    Snapshot current_;
    std::size_t acceptedSteps_ = 0;
};

} // namespace vehicle
