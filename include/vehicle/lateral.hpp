#pragma once

#include <array>
#include <cstddef>

namespace vehicle::lateral {

// Linear two-degree-of-freedom bicycle model (lateral velocity and yaw rate)
// at constant longitudinal speed. Reduced-order M1 model for analytic
// verification only; parameters are ASSUMED unless a later data freeze says
// otherwise (see docs/LATERAL_MODEL.md).
//
// Conventions (docs/ARCHITECTURE.md 4.2): SI units, body X forward, Y left,
// Z up. Yaw rate is positive counter-clockwise (left turn); front road-wheel
// steer angle is positive to the left.
//
// Assumptions: constant speed (longitudinal dynamics decoupled), linear tires
// (cornering stiffness), no roll or load transfer, flat road, small slip angles.

struct Parameters {
    double massKg = 1500.0;
    double yawInertiaKgM2 = 2500.0;
    double frontAxleToCgM = 1.2;
    double rearAxleToCgM = 1.5;
    double frontCorneringStiffnessNPerRad = 60000.0;
    double rearCorneringStiffnessNPerRad = 60000.0;
};

struct State {
    double lateralVelocityMps = 0.0; // body-frame v_y
    double yawRateRadS = 0.0;        // r, positive counter-clockwise
};

// Minimum longitudinal speed accepted by the model; below this the slip-angle
// definition is singular.
inline constexpr double minimumSpeedMps = 0.5;

// Throws std::invalid_argument for non-physical parameters or speed.
void validate(const Parameters& parameters, double speedMps);

// Analytic helpers validate parameters; non-finite computations throw std::runtime_error.
// Understeer gradient K = (m / L) * (b / Cf - a / Cr), in rad per (m/s^2).
// K > 0 is understeer, K = 0 neutral steer, K < 0 oversteer.
double understeerGradient(const Parameters& parameters);

// Steady-state yaw-rate gain r / delta = v / (L + K v^2) at constant speed.
// Gain and radius throw std::domain_error at L + K v^2 == 0; finite negative
// denominators remain available for oversteer analysis.
double steadyStateYawGain(const Parameters& parameters, double speedMps);

// Steady-state path radius R = (L + K v^2) / delta for a constant steer angle.
// A non-finite or zero steer angle throws std::invalid_argument.
double steadyStateRadiusM(const Parameters& parameters, double speedMps, double steerRad);

// True if the linearized system is asymptotically stable at this speed.
// The characteristic polynomial determinant equals
// Cf * Cr * L^2 - m * v^2 * (a * Cf - b * Cr) over m * Iz * v^2, which is
// positive exactly when L + K v^2 > 0.
bool isStableAtSpeed(const Parameters& parameters, double speedMps);

// External lateral force (body +Y, N) and yaw moment (body +Z, N*m) applied at
// the CG, e.g. an assumed crosswind side force. Defaults keep the pure model.
struct ExternalInput {
    double lateralForceN = 0;
    double yawMomentNm = 0;
};

// Advances the state by one fixed step with classical RK4 at constant speed
// and constant front steer angle; optional external force/moment at the CG.
// Invalid/non-finite inputs throw std::invalid_argument. Non-finite forces,
// derivatives, stages or endpoint throw std::runtime_error; inputs remain unchanged.
State advance(const Parameters& parameters, const State& state, double speedMps,
              double steerRad, double stepS, const ExternalInput& input = {});

// Pure candidate states of the same RK4 calculation. A coupled consumer can
// check its own domain at all stages before accepting any result; the standalone
// linear model does not acquire a contact/load assumption or mutable observer.
struct AdvanceStages {
    State endpoint;
    std::array<State, 4> stages;
};
AdvanceStages advanceWithStages(const Parameters& parameters, const State& state, double speedMps,
                                double steerRad, double stepS, const ExternalInput& input = {});

} // namespace vehicle::lateral
