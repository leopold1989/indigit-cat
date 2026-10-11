// Analytic verification of the linear bicycle model (vehicle/lateral.hpp).
// Tolerances and physical scales are fixed here before execution.
#include "vehicle/lateral.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <exception>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {

using vehicle::lateral::Parameters;
using vehicle::lateral::State;

void require(bool condition, const std::string& message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

// Relative error with a fixed physical scale, as in the project test policy.
void near(double actual, double expected, double relativeTolerance, double scale,
          const std::string& message) {
    require(std::isfinite(actual) && std::isfinite(expected), message + ": non-finite");
    const double error = std::abs(actual - expected) / std::max(std::abs(expected), scale);
    require(error <= relativeTolerance,
            message + ": actual=" + std::to_string(actual) +
                " expected=" + std::to_string(expected) +
                " relErr=" + std::to_string(error));
}

// Integrates from rest with a constant steer angle until the response settles.
State settle(const Parameters& p, double speedMps, double steerRad, double durationS, double stepS) {
    State s;
    const auto steps = static_cast<std::size_t>(std::llround(durationS / stepS));
    for (std::size_t i = 0; i < steps; ++i) {
        s = vehicle::lateral::advance(p, s, speedMps, steerRad, stepS);
    }
    return s;
}

// Understeer baseline: equal cornering stiffness, K > 0.
Parameters understeerCase() {
    return Parameters{};
}

// Neutral steer: b/Cf = a/Cr, so K = 0.
Parameters neutralCase() {
    Parameters p;
    p.rearCorneringStiffnessNPerRad = p.frontCorneringStiffnessNPerRad * p.frontAxleToCgM /
                                      p.rearAxleToCgM;
    return p;
}

// Oversteer: stiffer front axle, K < 0, critical speed sqrt(L / |K|) near 20.8 m/s.
Parameters oversteerCase() {
    Parameters p;
    p.frontCorneringStiffnessNPerRad = 80000.0;
    p.rearCorneringStiffnessNPerRad = 40000.0;
    return p;
}

// Steady-state yaw gain r/delta = v / (L + K v^2) matches time integration.
void steadyGainUndersteer() {
    const Parameters p = understeerCase();
    const double delta = 0.02;
    for (double v : {10.0, 20.0, 30.0}) {
        const State s = settle(p, v, delta, 40.0, 1e-3);
        const double expected = vehicle::lateral::steadyStateYawGain(p, v) * delta;
        near(s.yawRateRadS, expected, 1e-3, 1e-6,
             "steady yaw rate v=" + std::to_string(v));
    }
    require(vehicle::lateral::understeerGradient(p) > 0.0, "baseline must be understeer");
}

// Neutral steer: K = 0 exactly, so r/delta = v/L independent of the formula term.
void neutralSteer() {
    const Parameters p = neutralCase();
    // K has units rad/(m/s^2); typical magnitudes are ~1e-3, which fixes the scale.
    near(vehicle::lateral::understeerGradient(p), 0.0, 1e-9, 1e-3, "neutral K");
    const double delta = 0.02;
    const double v = 20.0;
    const State s = settle(p, v, delta, 40.0, 1e-3);
    const double wheelbase = p.frontAxleToCgM + p.rearAxleToCgM;
    near(s.yawRateRadS, v * delta / wheelbase, 1e-3, 1e-6, "neutral steady yaw rate");
}

// Steady-state radius from the formula equals v / r from time integration.
void steadyRadius() {
    const Parameters p = understeerCase();
    const double delta = 0.02;
    const double v = 20.0;
    const State s = settle(p, v, delta, 40.0, 1e-3);
    const double radiusFormula = vehicle::lateral::steadyStateRadiusM(p, v, delta);
    const double radiusSim = v / s.yawRateRadS;
    near(radiusSim, radiusFormula, 1e-3, 1e-3, "steady radius");
    // Lateral acceleration at steady state equals v * r.
    near(v * s.yawRateRadS, v * v / radiusFormula, 1e-3, 1e-3, "steady lateral acceleration");
}

// Oversteer stability boundary: stable below the critical speed, unstable above.
void stabilityBoundary() {
    const Parameters p = oversteerCase();
    const double wheelbase = p.frontAxleToCgM + p.rearAxleToCgM;
    const double criticalSpeed = std::sqrt(wheelbase / -vehicle::lateral::understeerGradient(p));
    require(criticalSpeed > 15.0 && criticalSpeed < 25.0, "critical speed expected near 20.8 m/s");

    const double perturbation = 0.01;
    const double slowSpeed = 0.6 * criticalSpeed;
    const double fastSpeed = 1.5 * criticalSpeed;
    require(vehicle::lateral::isStableAtSpeed(p, slowSpeed), "must be stable below critical speed");
    require(!vehicle::lateral::isStableAtSpeed(p, fastSpeed), "must be unstable above critical speed");

    State slow{0.0, perturbation};
    State fast{0.0, perturbation};
    for (int i = 0; i < 20000; ++i) {
        slow = vehicle::lateral::advance(p, slow, slowSpeed, 0.0, 1e-3);
        fast = vehicle::lateral::advance(p, fast, fastSpeed, 0.0, 1e-3);
    }
    require(std::abs(slow.yawRateRadS) < perturbation, "perturbation must decay below critical speed");
    require(std::abs(fast.yawRateRadS) > 10.0 * perturbation, "perturbation must grow above critical speed");
}

// Classical RK4 converges at fourth order: error ratio between halved steps near 16.
void convergenceOrder() {
    const Parameters p = understeerCase();
    const double v = 20.0;
    const double delta = 0.02;
    const double tEnd = 0.5;
    auto stateAt = [&](double stepS) {
        return settle(p, v, delta, tEnd, stepS);
    };
    const State reference = stateAt(1e-4);
    const double e1 = std::abs(stateAt(1e-2).yawRateRadS - reference.yawRateRadS);
    const double e2 = std::abs(stateAt(5e-3).yawRateRadS - reference.yawRateRadS);
    const double e3 = std::abs(stateAt(2.5e-3).yawRateRadS - reference.yawRateRadS);
    require(e2 > 0.0 && e3 > 0.0, "error must be non-zero to measure order");
    require(e1 / e2 >= 8.0, "order check: e(1e-2)/e(5e-3) must be >= 8 (RK4 ideal 16)");
    require(e2 / e3 >= 8.0, "order check: e(5e-3)/e(2.5e-3) must be >= 8 (RK4 ideal 16)");
}

// Invalid parameters, speeds and steer angles are rejected, never clamped.
void invalidInput() {
    Parameters bad;
    bad.massKg = 0.0;
    bool threw = false;
    try {
        (void)vehicle::lateral::steadyStateYawGain(bad, 20.0);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    require(threw, "zero mass must throw");

    threw = false;
    try {
        (void)vehicle::lateral::advance(understeerCase(), State{}, 0.1, 0.0, 1e-3);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    require(threw, "speed below minimum must throw");

    threw = false;
    try {
        (void)vehicle::lateral::steadyStateRadiusM(understeerCase(), 20.0, 0.0);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    require(threw, "zero steer must throw for radius");
}

using TestFn = void (*)();

}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: vehicle_lateral_tests <name>\n";
        return 2;
    }
    const std::string name = argv[1];
    const struct {
        const char* name;
        TestFn fn;
    } tests[] = {
        {"steady_gain_understeer", steadyGainUndersteer},
        {"neutral_steer", neutralSteer},
        {"steady_radius", steadyRadius},
        {"stability_boundary", stabilityBoundary},
        {"convergence_order", convergenceOrder},
        {"invalid_input", invalidInput},
    };
    for (const auto& test : tests) {
        if (name == test.name) {
            try {
                test.fn();
                std::cout << "PASS " << name << "\n";
                return 0;
            } catch (const std::exception& error) {
                std::cout << "FAIL " << name << ": " << error.what() << "\n";
                return 1;
            }
        }
    }
    std::cerr << "unknown test: " << name << "\n";
    return 2;
}
