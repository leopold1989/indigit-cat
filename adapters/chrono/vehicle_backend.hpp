// Minimal Chrono multibody backend check for the digital-vehicle project.
// Status: compiled-verified (not yet wired into the application layer).
//
// M0 decision-gate evidence for "Chrono single-vehicle constraints/tires on
// Windows": this adapter loads an official Chrono vehicle model (BMW E90) with
// TMeasy tires on a rigid terrain, applies scripted driver inputs, and reports
// plain SI snapshots (time, position, speed, acceleration, wheel speeds and
// tire normal loads). It mirrors the candidate IDynamicsBackend contract, but
// it is a standalone check: no application integration yet.
//
// Conventions follow docs/ARCHITECTURE.md section 4.2: SI units, right-handed
// Z-up world, body X forward / Y left. Chrono's vehicle frame already matches
// that convention, so no axis conversion is needed here.
#pragma once

#include <cstddef>
#include <memory>
#include <vector>

namespace vehicle_adapter {

// One wheel's state, sampled from Chrono subsystems (SI units).
struct WheelState {
    double axleSpeedRadS = 0.0;   // driven/rolling axle speed (suspension API)
    double normalLoadN = 0.0;     // tire ground reaction, +Z, global frame
};

// Flat, presentation-agnostic snapshot. A future IDynamicsBackend adapter maps
// this to the application snapshot type; this check does not depend on Qt.
struct Snapshot {
    double timeS = 0.0;
    double positionXM = 0.0;
    double positionYM = 0.0;
    double speedMps = 0.0;        // chassis X velocity, global +X
    double accelerationMps2 = 0.0;
    double yawRad = 0.0;          // chassis yaw about world +Z
    std::vector<WheelState> wheels;  // order: FL, FR, RL, RR
};

// Scripted driver input timeline (all times in seconds).
struct DriverSchedule {
    double throttleRampStartS = 1.0;  // throttle ramps 0 -> throttleFull here
    double throttleRampLengthS = 1.0;
    double throttleFull = 0.6;
    double brakeStartS = -1.0;        // < 0 disables braking
    double brakeFull = 0.8;
    double steerStartS = -1.0;        // < 0 disables steering
    double steerFull = 0.0;           // steering input (rad at the wheel)
};

// Chrono-backed single-vehicle simulation. Single owner, not thread safe.
class ChronoVehicleBackend {
  public:
    ChronoVehicleBackend();
    ~ChronoVehicleBackend();

    ChronoVehicleBackend(const ChronoVehicleBackend&) = delete;
    ChronoVehicleBackend& operator=(const ChronoVehicleBackend&) = delete;

    // Creates the BMW E90 model with TMeasy tires on flat rigid terrain.
    // Throws std::runtime_error if Chrono initialization fails.
    void initialize();

    // Advances one fixed step and returns the accepted snapshot.
    Snapshot step(double stepS, const DriverSchedule& schedule);

    double timeS() const;
    std::size_t stepCount() const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace vehicle_adapter
