// Analytic verification of the linear bicycle model (vehicle/lateral.hpp).
// Tolerances and physical scales are fixed here before execution.
#include "vehicle/lateral.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <exception>
#include <iostream>
#include <limits>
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

template <typename Error, typename Fn>
void rejects(Fn fn, const std::string& message) {
    bool threw = false;
    try {
        fn();
    } catch (const Error&) {
        threw = true;
    }
    require(threw, message);
}

void nonfiniteState() {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    const double inf = std::numeric_limits<double>::infinity();
    for (const State s : {State{nan, 0.0}, State{0.0, inf}, State{-inf, 0.0}, State{0.0, nan}}) {
        rejects<std::invalid_argument>([&] {
            (void)vehicle::lateral::advanceWithStages(Parameters{}, s, 20.0, 0.0, 1e-3);
        },
                                       "non-finite state must be rejected by standalone staged advance");
    }
}

void stageOverflow() {
    const State s{1.0, 0.0};
    rejects<std::runtime_error>([&] {
        (void)vehicle::lateral::advanceWithStages(Parameters{}, s, 20.0, 0.0,
                                                  std::numeric_limits<double>::max());
    },
                                "finite inputs producing overflowing RK4 stages must throw");
    require(s.lateralVelocityMps == 1.0 && s.yawRateRadS == 0.0, "failed step changed input");
    rejects<std::runtime_error>([&] {
        (void)vehicle::lateral::advance(Parameters{}, State{1e308, 0.0}, 20.0, 0.0, 1e-3);
    },
                                "finite state producing overflowing tire forces must throw");
}

void endpointOverflow() {
    Parameters p;
    p.massKg = p.yawInertiaKgM2 = p.frontAxleToCgM = p.rearAxleToCgM = 1.0;
    p.frontCorneringStiffnessNPerRad = p.rearCorneringStiffnessNPerRad = 1e-308;
    // Rates and stage states stay finite (~1e308); the weighted RK4 sum overflows.
    const State s{};
    const vehicle::lateral::ExternalInput input{1e308, 0.0};
    rejects<std::runtime_error>([&] {
        (void)vehicle::lateral::advanceWithStages(p, s, 1.0, 0.0, 1.0, input);
    },
                                "overflowing RK4 endpoint must throw");
    require(s.lateralVelocityMps == 0.0 && s.yawRateRadS == 0.0 && input.lateralForceN == 1e308,
            "failed endpoint calculation changed input");
}

void radiusNonfiniteSteer() {
    for (double steer : {std::numeric_limits<double>::quiet_NaN(),
                         std::numeric_limits<double>::infinity(),
                         -std::numeric_limits<double>::infinity()}) {
        rejects<std::invalid_argument>([&] {
            (void)vehicle::lateral::steadyStateRadiusM(Parameters{}, 20.0, steer);
        },
                                       "non-finite steer must throw for radius");
    }
}

void gradientInvalidParameters() {
    Parameters p;
    p.massKg = 0.0;
    rejects<std::invalid_argument>([&] { (void)vehicle::lateral::understeerGradient(p); },
                                   "standalone gradient must validate parameters");
}

void analyticOverflow() {
    const double huge = std::numeric_limits<double>::max();
    rejects<std::runtime_error>([&] { (void)vehicle::lateral::steadyStateYawGain(Parameters{}, huge); },
                                "overflowing denominator must not return zero gain");
    rejects<std::runtime_error>([&] { (void)vehicle::lateral::isStableAtSpeed(Parameters{}, huge); },
                                "overflow must not produce successful stability verdict");
    rejects<std::runtime_error>([&] { (void)vehicle::lateral::steadyStateRadiusM(Parameters{}, 20.0, 1e-308); },
                                "overflowing radius must throw");
    Parameters p;
    p.frontAxleToCgM = p.rearAxleToCgM = huge;
    rejects<std::runtime_error>([&] { (void)vehicle::lateral::understeerGradient(p); },
                                "overflowing wheelbase must throw");
}

Parameters exactOversteer() {
    Parameters p;
    p.massKg = p.yawInertiaKgM2 = 2.0;
    p.frontAxleToCgM = p.rearAxleToCgM = 1.0;
    p.frontCorneringStiffnessNPerRad = 2.0;
    p.rearCorneringStiffnessNPerRad = 1.0;
    return p;
}

void singularSteadyState() {
    // L=2 m and K=-0.5 s^2/m: L+K*v^2 is exactly zero at v=2 m/s.
    const Parameters p = exactOversteer();
    rejects<std::domain_error>([&] { (void)vehicle::lateral::steadyStateYawGain(p, 2.0); },
                               "singular yaw gain must throw");
    rejects<std::domain_error>([&] { (void)vehicle::lateral::steadyStateRadiusM(p, 2.0, 0.1); },
                               "singular equilibrium must not return zero radius");
    require(!vehicle::lateral::isStableAtSpeed(p, 2.0), "critical point is not asymptotically stable");
}

void analyticReference() {
    const Parameters p = exactOversteer();
    near(vehicle::lateral::understeerGradient(p), -0.5, 1e-10, 0.5, "hand-derived K");
    near(vehicle::lateral::steadyStateYawGain(p, 1.0), 2.0 / 3.0, 1e-10, 1.0, "subcritical gain");
    near(vehicle::lateral::steadyStateRadiusM(p, 1.0, 0.1), 15.0, 1e-10, 1.0, "subcritical radius");
    near(vehicle::lateral::steadyStateYawGain(p, 3.0), -1.2, 1e-10, 1.0, "supercritical gain");
    near(vehicle::lateral::steadyStateRadiusM(p, 3.0, 0.1), -25.0, 1e-10, 1.0, "supercritical radius");
    require(!vehicle::lateral::isStableAtSpeed(p, 3.0), "finite oversteer remains available");
}

void externalEquilibrium() {
    // At vx=10, vy=.2, r=.1 and delta=0: Fyf=-1920 N, Fyr=-300 N.
    // Fext=3720 N balances m*vx*r; Mext=1854 N*m cancels axle yaw moment.
    const Parameters p;
    for (double sign : {-1.0, 1.0}) {
        const State s{sign * 0.2, sign * 0.1};
        const vehicle::lateral::ExternalInput input{sign * 3720.0, sign * 1854.0};
        const auto result = vehicle::lateral::advanceWithStages(p, s, 10.0, 0.0, 0.01, input);
        auto check = [&](const State& candidate) {
            near(candidate.lateralVelocityMps, sign * 0.2, 1e-10, 0.2, "external balance vy");
            near(candidate.yawRateRadS, sign * 0.1, 1e-10, 0.1, "external balance yaw");
        };
        check(result.endpoint);
        for (const auto& stage : result.stages) {
            check(stage);
        }
        require(s.lateralVelocityMps == sign * 0.2 && s.yawRateRadS == sign * 0.1 &&
                    input.lateralForceN == sign * 3720.0 && input.yawMomentNm == sign * 1854.0,
                "successful candidate calculation changed input");
    }
}
using TestFn = void (*)();

} // namespace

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
        {"nonfinite_state", nonfiniteState},
        {"stage_overflow", stageOverflow},
        {"endpoint_overflow", endpointOverflow},
        {"radius_nonfinite_steer", radiusNonfiniteSteer},
        {"gradient_invalid_parameters", gradientInvalidParameters},
        {"analytic_overflow", analyticOverflow},
        {"singular_steady_state", singularSteadyState},
        {"analytic_reference", analyticReference},
        {"external_equilibrium", externalEquilibrium},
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
