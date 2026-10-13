#include "vehicle/extended.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <limits>
#include <numbers>
#include <sstream>
#include <stdexcept>
#include <string>

namespace vehicle {
namespace {

// All model constants below are assumed, uncalibrated demonstration inputs.
// Original G80-inspired combustion topology only, NOT a BMW engine/tire map,
// manufacturer transmission/differential model or fuel/battery energy model.
constexpr double g = 9.80665;
constexpr double idleOmega = 800.0 * (2.0 * std::numbers::pi / 60.0);
constexpr double passiveVelocityMps = 0.1;
constexpr std::size_t maximumPublicSteps = 36000000;
constexpr std::size_t maximumSubstepsPerStep = 100000;
constexpr std::array<double, 7> rpmAxis{800, 1500, 2500, 4500, 5500, 6500, 7200};
constexpr std::array<double, 7> torqueAxis{140, 220, 360, 390, 370, 310, 0};

std::string diagnostic(const char* subsystem, double t, const std::string& detail) {
    std::ostringstream out;
    out << "vehicle assumed-extended [" << subsystem << "] t="
        << std::setprecision(17) << t << " s: " << detail;
    return out.str();
}

[[noreturn]] void fail(const char* subsystem, double t, const std::string& detail) {
    throw std::runtime_error(diagnostic(subsystem, t, detail));
}

void validate(const ExtendedConfig& c) {
    if (c.mappedAero)
        validateMappedAero(*c.mappedAero);
    const auto range = [](double x, double lo, double hi, const char* name) {
        if (!std::isfinite(x) || x < lo || x > hi) {
            throw std::invalid_argument(diagnostic("config", 0, std::string(name) + " must be finite in [" + std::to_string(lo) + "," + std::to_string(hi) + "]"));
        }
    };
    const auto& b = c.base;
    if (b.powertrain != Powertrain::Combustion && b.powertrain != Powertrain::Electric) {
        throw std::invalid_argument(diagnostic("config", 0, "invalid powertrain enum"));
    }
    if (c.road != RoadCondition::Dry && c.road != RoadCondition::Wet &&
        c.road != RoadCondition::Snow && c.road != RoadCondition::Ice) {
        throw std::invalid_argument(diagnostic("config", 0, "invalid road enum"));
    }
    range(b.massKg, 100, 20000, "base.massKg");
    range(b.wheelRadiusM, 0.1, 1, "base.wheelRadiusM");
    range(b.dragAreaM2, 0, 20, "base.dragAreaM2");
    range(b.rollingCoefficient, 0, 0.2, "base.rollingCoefficient");
    range(b.frictionCoefficient, 0.01, 2, "base.frictionCoefficient");
    // Compatibility field only: atmosphere below replaces this density.
    range(b.airDensityKgM3, 0.05, 5, "base.airDensityKgM3");
    range(b.initialSpeedMps, 0, 100, "base.initialSpeedMps");
    range(b.durationS, std::numeric_limits<double>::min(), 3600, "base.durationS");
    range(b.stepS, 0.0001, 0.01, "base.stepS");
    range(b.throttle, 0, 1, "base.throttle");
    range(b.brake, 0, 1, "base.brake");
    range(b.windMps, -100, 100, "base.windMps");
    range(c.payloadKg, 0, 20000, "payloadKg");
    range(b.massKg + c.payloadKg, 100, 30000, "total massKg");
    range(c.ambientTemperatureK, 223.15, 333.15, "ambientTemperatureK");
    range(c.roadTemperatureK, 223.15, 333.15, "roadTemperatureK");
    range(c.altitudeM, -500, 5000, "altitudeM");
    range(c.tirePressurePa, 100000, 400000, "tirePressurePa");
    range(c.accessoryPowerW, 0, 20000, "accessoryPowerW");
    range(c.roofDragAreaM2, 0, 10, "roofDragAreaM2");
    range(c.initialEngineTemperatureK, 223.15, 473.15, "initialEngineTemperatureK");
    range(c.initialTireTemperatureK, 223.15, 473.15, "initialTireTemperatureK");
    range(c.tireHeatCapacityJPerK, 100, 1e7, "tireHeatCapacityJPerK");
    range(c.engineHeatCapacityJPerK, 1000, 1e7, "engineHeatCapacityJPerK");
    range(c.tireGripOptimalTemperatureK, 273.15, 373.15, "tireGripOptimalTemperatureK");
    range(c.engineDerateTemperatureK, 333.15, 433.15, "engineDerateTemperatureK");
    range(c.wheelInertiaKgM2, 0.05, 100, "wheelInertiaKgM2");
    range(c.tireStiffnessN, 100, 1e6, "tireStiffnessN");
    range(c.frontTrackM, 0.5, 3, "frontTrackM");
    range(c.rearTrackM, 0.5, 3, "rearTrackM");
    range(c.frontRollStiffnessFraction, 0, 1, "frontRollStiffnessFraction");
    range(c.slipRegularizationMps, 0.1, 10, "slipRegularizationMps");
    range(c.turboRiseTimeS, 0.01, 20, "turboRiseTimeS");
    range(c.turboFallTimeS, 0.01, 20, "turboFallTimeS");
    range(c.shiftDurationS, 0.01, 2, "shiftDurationS");
    range(c.finalDriveRatio, 0.1, 10, "finalDriveRatio");
    range(c.wheelbaseM, 1.0, 6.0, "wheelbaseM");
    range(c.cgHeightM, 0.0, 2.0, "cgHeightM");
    range(c.frontStaticLoadFraction, 0.05, 0.95, "frontStaticLoadFraction");
    range(c.steerAngleRad, -0.8, 0.8, "steerAngleRad");
    range(c.crossWindMps, -100, 100, "crossWindMps");
    range(c.crossWindDragAreaM2, 0, 20, "crossWindDragAreaM2");
    range(c.lateralAssumed.massKg, 100, 20000, "lateralAssumed.massKg");
    range(c.lateralAssumed.yawInertiaKgM2, 100, 1e5, "lateralAssumed.yawInertiaKgM2");
    range(c.lateralAssumed.frontAxleToCgM, 0.2, 3, "lateralAssumed.frontAxleToCgM");
    range(c.lateralAssumed.rearAxleToCgM, 0.2, 3, "lateralAssumed.rearAxleToCgM");
    range(c.lateralAssumed.frontCorneringStiffnessNPerRad, 1e3, 1e6,
          "lateralAssumed.frontCorneringStiffnessNPerRad");
    range(c.lateralAssumed.rearCorneringStiffnessNPerRad, 1e3, 1e6,
          "lateralAssumed.rearCorneringStiffnessNPerRad");
    range(c.frontDriveTorqueFraction, 0, 1, "frontDriveTorqueFraction");
    if (b.powertrain == Powertrain::Electric && c.frontDriveTorqueFraction != 0) {
        throw std::invalid_argument(diagnostic("config", 0,
                                               "electric demo supports RWD only; frontDriveTorqueFraction must be zero"));
    }
    for (std::size_t i = 0; i < c.gearRatios.size(); ++i) {
        range(c.gearRatios[i], 0.1, 12, "gearRatios");
        if (i && c.gearRatios[i - 1] <= c.gearRatios[i]) {
            throw std::invalid_argument(diagnostic("config", 0,
                                                   "gearRatios must be strictly decreasing and positive"));
        }
    }
    if (std::ceil(b.durationS / b.stepS) > static_cast<double>(maximumPublicSteps)) {
        throw std::invalid_argument(diagnostic("config", 0, "accepted step count exceeds bound"));
    }
}

// Continuous coordinates AND every energy quadrature use the same DP5(4)
// tableau. Evaluation/trials have no access to the experiment's mutable state.
enum Index : std::size_t {
    X,
    V,
    WF,
    WR,
    AF,
    AR,
    TF,
    TR,
    TE,
    BOOST,
    SOURCE,
    AERO,
    SLIP,
    BRAKE,
    ROLL,
    ENGINEBRAKE,
    TIREHEAT,
    TIRECOOL,
    ENGINEHEAT,
    ENGINECOOL,
    N
};
using State = std::array<double, N>;

struct Control {
    int gear = 1;
    ShiftPhase phase = ShiftPhase::Engaged;
    AeroKinematics aeroHold;
};

double totalMass(const ExtendedConfig& c) {
    return c.base.massKg + c.payloadKg;
}

double density(const ExtendedConfig& c) {
    // Dry-air standard-pressure approximation, not humid/weather atmosphere:
    // valid altitude [-500,5000] m and ambient [223.15,333.15] K.
    const double p = 101325.0 * std::pow(1.0 - 2.25577e-5 * c.altitudeM, 5.25588);
    return p / (287.05 * c.ambientTemperatureK);
}

double roadFactor(RoadCondition road) {
    switch (road) {
    case RoadCondition::Dry:
        return 1;
    case RoadCondition::Wet:
        return 0.65;
    case RoadCondition::Snow:
        return 0.30;
    case RoadCondition::Ice:
        return 0.12;
    }
    throw std::logic_error("validated road enum changed");
}

double ratio(const ExtendedConfig& c, const Control& control) {
    return c.base.powertrain == Powertrain::Electric ? 9.0 : c.finalDriveRatio * c.gearRatios[static_cast<std::size_t>(control.gear - 1)];
}

double engineEnvelope(double omega) {
    const double rpm = omega * (60.0 / (2.0 * std::numbers::pi));
    if (rpm <= rpmAxis.front())
        return torqueAxis.front();
    if (rpm >= rpmAxis.back())
        return 0;
    for (std::size_t i = 1; i < rpmAxis.size(); ++i) {
        if (rpm <= rpmAxis[i]) {
            const double q = (rpm - rpmAxis[i - 1]) / (rpmAxis[i] - rpmAxis[i - 1]);
            return torqueAxis[i - 1] + q * (torqueAxis[i] - torqueAxis[i - 1]);
        }
    }
    throw std::logic_error("finite engine lookup failed");
}

struct Evaluation {
    State derivative{};
    std::array<AxleSnapshot, 2> axles{};
    double aero = 0;
    double reaction = 0;
    double acceleration = 0;
    double shaftOmega = 0;
    double driveTorque = 0;
    double engineBrakeTorque = 0;
    double engineFactor = 1;
    double engineInput = 0;
    double engineCooling = 0;
    MappedAeroSample mappedAero;
};

Evaluation evaluate(const ExtendedConfig& c, const Control& control,
                    const State& y, double time, bool supportAtRest) {
    for (const double value : y) {
        if (!std::isfinite(value))
            fail("trial", time, "non-finite continuous state");
    }
    Evaluation e;
    State& d = e.derivative;
    const auto& b = c.base;
    const double r = b.wheelRadiusM;
    const double mass = totalMass(c);
    const double relative = y[V] - b.windMps;
    if (c.mappedAero) {
        try {
            e.mappedAero = evaluateMappedAero(*c.mappedAero, y[V], control.aeroHold,
                                              b.windMps, c.crossWindMps, density(c));
        } catch (const std::domain_error& error) {
            throw std::domain_error(diagnostic("aeromap", time, error.what()));
        }
        e.aero = e.mappedAero.wrench.forceN[0];
    } else {
        e.aero = -0.5 * density(c) * (b.dragAreaM2 + c.roofDragAreaM2) *
                 relative * std::abs(relative);
    }
    const double gearing = ratio(c, control);
    const bool ice = b.powertrain == Powertrain::Combustion;
    const std::array<double, 2> fractions{
        c.frontDriveTorqueFraction, 1.0 - c.frontDriveTorqueFraction};
    const double coupledWheelOmega = fractions[0] * y[WF] + fractions[1] * y[WR];
    // Ideal algebraic coupling is power-conjugate to the fixed torque split.
    // Idle-floor lookup/heat is a separate assumed surrogate, not delivered
    // shaft power or a dynamically modeled slipping clutch/center differential.
    e.shaftOmega = coupledWheelOmega * gearing;
    const double engineOmega = std::max(idleOmega, e.shaftOmega);
    double torque = 0;
    if (ice) {
        // Smooth bounded derating [0.25,1], no calibrated overheat curve.
        e.engineFactor = 0.625 - 0.375 *
                                     std::tanh((y[TE] - c.engineDerateTemperatureK) / 10.0);
        const double envelope = engineEnvelope(engineOmega) *
                                (0.55 + 0.45 * y[BOOST]) * e.engineFactor *
                                std::pow(density(c) / (101325.0 / (287.05 * 293.15)), 0.7);
        const bool engaged = control.phase == ShiftPhase::Engaged;
        if (engaged) {
            torque = std::max(0.0, b.throttle * envelope -
                                       c.accessoryPowerW / engineOmega) *
                     gearing;
        }
        if (b.throttle <= 1e-6 && engaged) {
            e.engineBrakeTorque = gearing *
                                  (22.0 + 0.018 * (engineOmega - idleOmega)) *
                                  std::tanh(coupledWheelOmega * r / passiveVelocityMps);
        }
        const double target = engaged ? b.throttle : 0.0;
        const double tau = target >= y[BOOST] ? c.turboRiseTimeS : c.turboFallTimeS;
        d[BOOST] = (target - y[BOOST]) / tau;
        // External assumed heat: idle warms even without delivered wheel work.
        // It is deliberately NOT inferred fuel consumption or a DFCO claim.
        e.engineInput = 8000.0 +
                        0.30 * (engaged ? b.throttle * envelope * engineOmega : 0.0);
        e.engineCooling = (150.0 + 25.0 * std::sqrt(std::abs(y[V]))) *
                          (y[TE] - c.ambientTemperatureK);
        d[TE] = (e.engineInput - e.engineCooling) / c.engineHeatCapacityJPerK;
    } else {
        const double omega = std::abs(e.shaftOmega);
        const double envelope = omega <= 90000.0 / 260.0 ? 260.0 : 90000.0 / omega;
        // Accessory mechanical demand reduces available drive only; this is
        // neither battery power nor SOC. No regeneration, engine or boost.
        const double demand = b.throttle * envelope;
        const double accessoryTorque = c.accessoryPowerW /
                                       std::max(90000.0 / 260.0, omega);
        torque = std::max(0.0, demand - accessoryTorque) * gearing;
    }
    e.driveTorque = torque; // Never reserve/cap a second friction budget.
    // Quasi-static longitudinal load transfer. Axle force is first estimated with
    // the static split to obtain acceleration, then re-evaluated with the
    // transferred split; total vertical load is conserved exactly. Assumed
    // chassis geometry (wheelbase/CG height/static front share), NOT measured.
    const double staticFront = mass * g * c.frontStaticLoadFraction;
    const double staticRear = mass * g * (1.0 - c.frontStaticLoadFraction);
    const auto axleLongitudinalForce = [&](std::size_t a, double normalForceN) {
        const std::size_t wi = a == 0 ? WF : WR;
        const std::size_t ti = a == 0 ? TF : TR;
        const double slipVelocity = r * y[wi] - y[V];
        const double slipRatio = slipVelocity /
                                 std::max(std::abs(y[V]), c.slipRegularizationMps);
        const double temperatureOffset = (y[ti] - c.tireGripOptimalTemperatureK) / 45.0;
        const double grip = 0.45 + 0.55 * std::exp(-temperatureOffset * temperatureOffset);
        const double limit = b.frictionCoefficient * roadFactor(c.road) * grip * normalForceN;
        if (limit <= 0)
            return 0.0;
        return limit * std::tanh(c.tireStiffnessN * slipRatio / limit);
    };
    const double netStatic = axleLongitudinalForce(0, staticFront) +
                             axleLongitudinalForce(1, staticRear) + e.aero;
    const double transfer = mass * (netStatic / mass) * c.cgHeightM / c.wheelbaseM;
    const double frontLoad = std::max(0.0, staticFront - transfer);
    const double rearLoad = std::max(0.0, staticRear + transfer);
    for (std::size_t a = 0; a < 2; ++a) {
        const std::size_t wi = a == 0 ? WF : WR;
        const std::size_t ai = a == 0 ? AF : AR;
        const std::size_t ti = a == 0 ? TF : TR;
        auto& s = e.axles[a];
        s.wheelSpeedRadS = y[wi];
        s.wheelAngleRad = y[ai];
        s.tireTemperatureK = y[ti];
        s.normalForceN = a == 0 ? frontLoad : rearLoad;
        s.slipVelocityMps = r * y[wi] - y[V];
        s.slipRatio = s.slipVelocityMps /
                      std::max(std::abs(y[V]), c.slipRegularizationMps);
        const double temperatureOffset = (y[ti] - c.tireGripOptimalTemperatureK) / 45.0;
        // Smooth cold/hot grip in (0.45,1], a demo envelope, not tire data.
        const double grip = 0.45 + 0.55 *
                                       std::exp(-temperatureOffset * temperatureOffset);
        s.effectiveFriction = b.frictionCoefficient * roadFactor(c.road) * grip;
        const double limit = s.effectiveFriction * s.normalForceN;
        s.longitudinalForceN = limit * std::tanh(c.tireStiffnessN * s.slipRatio / limit);
        s.slipPowerW = s.slipVelocityMps * s.longitudinalForceN;
        // Passive torques are signed resistance magnitudes, bounded and zero
        // at omega=0. They oppose BOTH signs without explicit Euler clamping.
        const double sign = std::tanh(r * y[wi] / passiveVelocityMps);
        s.brakeTorqueNm = b.brake * b.frictionCoefficient * roadFactor(c.road) *
                          s.normalForceN * r * sign;
        s.rollingTorqueNm = b.rollingCoefficient * (240000.0 / c.tirePressurePa) *
                            s.normalForceN * r * sign;
        s.tireHeatInputW = 0.8 * s.slipPowerW;
        s.tireCoolingW = 35.0 * (y[ti] - c.roadTemperatureK) +
                         (20.0 + 10.0 * std::sqrt(std::abs(y[V]))) *
                             (y[ti] - c.ambientTemperatureK);
        s.driveTorqueNm = fractions[a] * torque;
        s.engineBrakeTorqueNm = fractions[a] * e.engineBrakeTorque;
        d[wi] = (s.driveTorqueNm - r * s.longitudinalForceN - s.brakeTorqueNm -
                 s.rollingTorqueNm - s.engineBrakeTorqueNm) /
                c.wheelInertiaKgM2;
        d[ai] = y[wi];
        d[ti] = (s.tireHeatInputW - s.tireCoolingW) / c.tireHeatCapacityJPerK;
        d[SLIP] += s.slipPowerW;
        d[BRAKE] += s.brakeTorqueNm * y[wi];
        d[ROLL] += s.rollingTorqueNm * y[wi];
        d[SOURCE] += s.driveTorqueNm * y[wi];
        d[ENGINEBRAKE] += s.engineBrakeTorqueNm * y[wi];
        d[TIREHEAT] += s.tireHeatInputW;
        d[TIRECOOL] += s.tireCoolingW; // Signed: warm surroundings can add heat.
    }
    const double net = e.axles[0].longitudinalForceN +
                       e.axles[1].longitudinalForceN + e.aero;
    // Trial continuation permits signed v to locate the stop event. Accepted
    // states are forward-only. Reaction at rest has exactly zero actual work.
    if (supportAtRest && y[V] <= 0 && net < 0)
        e.reaction = -net;
    e.acceleration = (net + e.reaction) / mass;
    d[X] = y[V];
    d[V] = e.acceleration;
    d[AERO] = e.aero * y[V];
    d[ENGINEHEAT] = e.engineInput;
    d[ENGINECOOL] = e.engineCooling;
    for (const double value : d) {
        if (!std::isfinite(value))
            fail("model", time, "non-finite force/thermal derivative");
    }
    return e;
}

struct Trial {
    State state{};
    double error = 0;
    unsigned warnings = 0;
};

// Dormand-Prince 5(4), with embedded local error control and a conservative
// stiffness-derived fixed ceiling. Every retry starts from the same state.
Trial trial(const ExtendedConfig& c, const Control& control, const State& y,
            double h, double t, bool support) {
    std::array<State, 7> k{};
    Trial result;
    const auto first = evaluate(c, control, y, t, support);
    k[0] = first.derivative;
    result.warnings |= first.mappedAero.warnings;
    const auto stage = [&](std::size_t n, double fraction,
                           const std::array<double, 7>& weights) {
        State z = y;
        for (std::size_t i = 0; i < N; ++i) {
            double sum = 0;
            for (std::size_t j = 0; j < n; ++j)
                sum += weights[j] * k[j][i];
            z[i] += h * sum;
        }
        const auto evaluated = evaluate(c, control, z, t + fraction * h, support);
        k[n] = evaluated.derivative;
        result.warnings |= evaluated.mappedAero.warnings;
    };
    stage(1, 1.0 / 5, {1.0 / 5, 0, 0, 0, 0, 0, 0});
    stage(2, 3.0 / 10, {3.0 / 40, 9.0 / 40, 0, 0, 0, 0, 0});
    stage(3, 4.0 / 5, {44.0 / 45, -56.0 / 15, 32.0 / 9, 0, 0, 0, 0});
    stage(4, 8.0 / 9, {19372.0 / 6561, -25360.0 / 2187, 64448.0 / 6561, -212.0 / 729, 0, 0, 0});
    stage(5, 1, {9017.0 / 3168, -355.0 / 33, 46732.0 / 5247, 49.0 / 176, -5103.0 / 18656, 0, 0});
    constexpr std::array<double, 7> fifth{35.0 / 384, 0, 500.0 / 1113,
                                          125.0 / 192, -2187.0 / 6784, 11.0 / 84, 0};
    stage(6, 1, fifth);
    constexpr std::array<double, 7> fourth{5179.0 / 57600, 0, 7571.0 / 16695,
                                           393.0 / 640, -92097.0 / 339200, 187.0 / 2100, 1.0 / 40};
    for (std::size_t i = 0; i < N; ++i) {
        double sum = 0, error = 0;
        for (std::size_t j = 0; j < 7; ++j) {
            sum += fifth[j] * k[j][i];
            error += (fifth[j] - fourth[j]) * k[j][i];
        }
        result.state[i] = y[i] + h * sum;
        const double atol = i >= SOURCE ? 1e-5 : (i == TF || i == TR || i == TE ? 1e-7 : 1e-9);
        const double scale = atol + 1e-8 * std::max(std::abs(y[i]), std::abs(result.state[i]));
        result.error = std::max(result.error, std::abs(h * error) / scale);
    }
    if (!std::isfinite(result.error))
        fail("integrator", t, "non-finite embedded error");
    return result;
}

double microstepCeiling(const ExtendedConfig& c) {
    const double r = c.base.wheelRadiusM;
    const double normal = 0.5 * totalMass(c) * g;
    const double passiveTorque = (c.base.brake * c.base.frictionCoefficient *
                                      roadFactor(c.road) +
                                  c.base.rollingCoefficient * 240000.0 / c.tirePressurePa) *
                                 normal * r;
    const double tireRate = c.tireStiffnessN / c.slipRegularizationMps *
                            (r * r / c.wheelInertiaKgM2 + 2.0 / totalMass(c));
    const double gear = c.finalDriveRatio * c.gearRatios.front();
    const double engineBrakeRate = c.base.powertrain == Powertrain::Combustion &&
                                           c.base.throttle <= 1e-6
                                       ? gear * (22 + 0.018 * 1000) * r /
                                                 (passiveVelocityMps * c.wheelInertiaKgM2) +
                                             0.018 * gear * gear / c.wheelInertiaKgM2
                                       : 0;
    const double rate = tireRate + passiveTorque * r / (passiveVelocityMps * c.wheelInertiaKgM2) + engineBrakeRate +
                        1 / std::min(c.turboRiseTimeS, c.turboFallTimeS) +
                        500 / std::min(c.tireHeatCapacityJPerK, c.engineHeatCapacityJPerK) +
                        (c.mappedAero ? 0.0 : density(c) * (c.base.dragAreaM2 + c.roofDragAreaM2) * 400 / totalMass(c));
    return std::min(c.base.stepS, 0.8 / rate);
}

void checkState(const State& y, double t) {
    for (double v : y) {
        if (!std::isfinite(v))
            fail("state", t, "non-finite candidate");
    }
    if (y[X] < 0 || y[V] < 0 || y[V] > 200 || y[WF] < 0 || y[WR] < 0 ||
        y[WF] > 10000 || y[WR] > 10000) {
        fail("domain", t, "candidate outside forward v [0,200] m/s or wheel [0,10000] rad/s");
    }
    for (const auto i : {TF, TR, TE}) {
        if (y[i] < 200 || y[i] > 550) {
            fail("thermal", t, "candidate temperature outside [200,550] K; index=" + std::to_string(i) + " value=" + std::to_string(y[i]));
        }
    }
    if (y[BOOST] < 0 || y[BOOST] > 1)
        fail("turbo", t, "candidate boost outside [0,1]");
    for (const auto i : {SLIP, BRAKE, ROLL, ENGINEBRAKE, TIREHEAT, ENGINEHEAT}) {
        if (y[i] < 0)
            fail("energy", t, "negative candidate dissipative/input integral");
    }
}

State unpack(const ExtendedSnapshot& s) {
    return {s.motion.positionM, s.motion.speedMps,
            s.axles[0].wheelSpeedRadS, s.axles[1].wheelSpeedRadS,
            s.axles[0].wheelAngleRad, s.axles[1].wheelAngleRad,
            s.axles[0].tireTemperatureK, s.axles[1].tireTemperatureK,
            s.engineTemperatureK, s.boostFraction, s.sourceWorkJ, s.aeroWorkJ,
            s.slipEnergyJ, s.brakeEnergyJ, s.rollingEnergyJ, s.engineBrakeEnergyJ,
            s.tireHeatInputJ, s.tireCoolingJ, s.engineHeatInputJ, s.engineCoolingJ};
}

ExtendedSnapshot makeSnapshot(const ExtendedConfig& c, const State& y,
                              const Control& control, double t, RunStatus status,
                              std::size_t substeps) {
    checkState(y, t);
    const Evaluation e = evaluate(c, control, y, t, true);
    ExtendedSnapshot s;
    auto& m = s.motion;
    m.timeS = t;
    m.positionM = y[X];
    m.speedMps = y[V];
    m.accelerationMps2 = e.acceleration;
    m.driveForceN = e.driveTorque / c.base.wheelRadiusM; // Torque-equivalent ONLY.
    m.brakeForceN = -(e.axles[0].brakeTorqueNm + e.axles[1].brakeTorqueNm) /
                    c.base.wheelRadiusM;
    m.rollingForceN = -(e.axles[0].rollingTorqueNm + e.axles[1].rollingTorqueNm) /
                      c.base.wheelRadiusM;
    m.aeroForceN = e.aero;
    m.normalForceN = totalMass(c) * g;
    m.gravityForceN = -m.normalForceN;
    m.shaftSpeedRadS = e.shaftOmega;
    m.shaftTorqueNm = e.driveTorque / ratio(c, control);
    m.wheelAngleRad = y[AR]; // Rear display channel, NOT position/R.
    m.mechanicalPowerW = e.derivative[SOURCE];
    m.kineticEnergyJ = 0.5 * totalMass(c) * y[V] * y[V]; // Translation only.
    m.workJ = y[SOURCE] + y[AERO];                       // Signed external mechanical work.
    m.dissipatedEnergyJ = y[SLIP] + y[BRAKE] + y[ROLL] + y[ENGINEBRAKE];
    m.status = status;
    s.axles = e.axles;
    for (auto& axle : s.axles) // ay = 0 split; step() overwrites at endpoint ay.
        axle.leftNormalForceN = axle.rightNormalForceN = 0.5 * axle.normalForceN;
    s.relativeAirSpeedMps = y[V] - c.base.windMps;
    if (c.mappedAero) {
        s.mappedAero = e.mappedAero;
        s.relativeAirSpeedMps = e.mappedAero.speedMps;
        s.mappedAeroStep.warnings = e.mappedAero.warnings;
    }
    s.airDensityKgM3 = density(c);
    s.gear = control.gear;
    s.shiftPhase = control.phase;
    s.boostFraction = y[BOOST];
    s.engineTemperatureK = y[TE]; // EV: unchanged placeholder; no engine semantics.
    s.engineHeatInputW = e.engineInput;
    s.engineCoolingW = e.engineCooling;
    s.engineTorqueFactor = e.engineFactor;
    s.sourcePowerW = e.derivative[SOURCE];
    s.driveTorqueNm = e.driveTorque;
    s.engineBrakeTorqueNm = e.engineBrakeTorque;
    s.frontDriveTorqueFraction = c.frontDriveTorqueFraction;
    s.slipEnergyJ = y[SLIP];
    s.brakeEnergyJ = y[BRAKE];
    s.rollingEnergyJ = y[ROLL];
    s.engineBrakeEnergyJ = y[ENGINEBRAKE];
    s.aeroWorkJ = y[AERO];
    s.sourceWorkJ = y[SOURCE];
    s.wheelKineticEnergyJ = 0.5 * c.wheelInertiaKgM2 *
                            (y[WF] * y[WF] + y[WR] * y[WR]);
    const double initialWheel = c.base.initialSpeedMps / c.base.wheelRadiusM;
    const double initialK = 0.5 * totalMass(c) * c.base.initialSpeedMps *
                                c.base.initialSpeedMps +
                            c.wheelInertiaKgM2 * initialWheel * initialWheel;
    s.mechanicalEnergyResidualJ = m.kineticEnergyJ + s.wheelKineticEnergyJ -
                                  initialK - m.workJ + m.dissipatedEnergyJ;
    m.energyResidualJ = s.mechanicalEnergyResidualJ; // Includes wheel K, unlike legacy.
    s.tireHeatInputJ = y[TIREHEAT];
    s.tireCoolingJ = y[TIRECOOL];
    s.engineHeatInputJ = y[ENGINEHEAT];
    s.engineCoolingJ = y[ENGINECOOL];
    s.thermalEnergyResidualJ = c.tireHeatCapacityJPerK *
                                   (y[TF] + y[TR] - 2 * c.initialTireTemperatureK) +
                               c.engineHeatCapacityJPerK * (y[TE] - c.initialEngineTemperatureK) -
                               y[TIREHEAT] + y[TIRECOOL] - y[ENGINEHEAT] + y[ENGINECOOL];
    s.domainReactionN = e.reaction;
    s.internalSubsteps = substeps; // Cumulative accepted microsegments only.
    for (const double value : {m.driveForceN, m.kineticEnergyJ, m.workJ,
                               m.dissipatedEnergyJ, s.wheelKineticEnergyJ, s.mechanicalEnergyResidualJ,
                               s.thermalEnergyResidualJ}) {
        if (!std::isfinite(value))
            fail("snapshot", t, "non-finite output/budget");
    }
    return s;
}

void requireUsable(const ExtendedSnapshot& s, const char* operation) {
    if (s.motion.status == RunStatus::Failed) {
        throw std::logic_error(diagnostic("lifecycle", s.motion.timeS,
                                          std::string(operation) + " requires reset after failure"));
    }
}

} // namespace

void validateMappedAero(const MappedAeroConfig& c) {
    aero::validate(c.map); // General six-component importer remains general.
    if (c.policy != aero::LookupPolicy::Scientific && c.policy != aero::LookupPolicy::Exploratory)
        throw std::invalid_argument("extended aeromap: invalid lookup policy");
    if (!std::isfinite(c.rideHeightM))
        throw std::invalid_argument("extended aeromap: ride height must be finite SI m");
    const auto& m = c.map;
    if (c.policy == aero::LookupPolicy::Scientific &&
        (c.rideHeightM < m.validity.rideHeightM.lo || c.rideHeightM > m.validity.rideHeightM.hi))
        throw std::invalid_argument("extended aeromap: scientific ride height outside declared validity");
    for (const auto& [name, range] : {std::pair{"pitch", m.validity.pitchRad},
                                      std::pair{"roll", m.validity.rollRad}})
        if (range.lo != 0 || range.hi != 0)
            throw std::invalid_argument(std::string("extended aeromap: unsupported ") + name + " validity must be [0,0]");
    for (std::size_t i = 0; i < m.coefficients.size(); ++i) {
        const auto& n = m.coefficients[i];
        const auto reject = [&](const char* component) {
            std::ostringstream out;
            out << "extended aeromap: node " << i << " unsupported " << component
                << "; reference point (from CG, body m)=[" << std::setprecision(17)
                << m.momentReferencePointBodyM[0] << ',' << m.momentReferencePointBodyM[1]
                << ',' << m.momentReferencePointBodyM[2] << ']';
            throw std::invalid_argument(out.str());
        };
        if (n.cz != 0)
            reject("Cz");
        if (n.cmx != 0)
            reject("CMx");
        if (n.cmy != 0)
            reject("CMy");
        // Check factors, never an underflow-prone product, across ALL nodes.
        if (m.momentReferencePointBodyM[2] != 0 && n.cy != 0)
            reject("CG Mx induced by r.z*Cy");
        if (m.momentReferencePointBodyM[2] != 0 && n.cx != 0)
            reject("CG My induced by r.z*Cx");
    }
}

MappedAeroSample evaluateMappedAero(const MappedAeroConfig& c, double vx,
                                    AeroKinematics k, double wind, double crosswind, double rho) {
    for (const double value : {vx, k.lateralVelocityMps, k.headingRad, wind, crosswind, rho})
        if (!std::isfinite(value))
            throw std::domain_error("extended aeromap: non-finite kinematics/density");
    if (!(rho > 0))
        throw std::domain_error("extended aeromap: density must be positive");
    MappedAeroSample out;
    out.rideHeightM = c.rideHeightM;
    out.relativeX = vx - wind * std::cos(k.headingRad);
    out.relativeY = k.lateralVelocityMps + wind * std::sin(k.headingRad) - crosswind;
    out.speedMps = std::hypot(out.relativeX, out.relativeY);
    if (!std::isfinite(out.speedMps))
        throw std::domain_error("extended aeromap: non-finite relative air speed");
    if (out.speedMps == 0)
        return out; // no atan2, no lookup, no invented beta, no proxy fallback
    out.betaDefined = true;
    out.betaRad = std::atan2(out.relativeY, out.relativeX);
    const auto found = aero::lookup(c.map, {out.speedMps, out.betaRad, c.rideHeightM, 0, 0}, c.policy);
    out.warnings = found.warnings;
    out.wrench = aero::bodyWrench(c.map, found.coefficients, rho, out.speedMps);
    for (const auto& values : {out.wrench.forceN, out.wrench.momentAtCgNm})
        for (const double value : values)
            if (!std::isfinite(value))
                throw std::domain_error("extended aeromap: non-finite body wrench");
    return out;
}

std::array<WheelNormalLoads, 2> quasiStaticWheelLoads(const ExtendedConfig& c,
                                                      const std::array<double, 2>& axleNormalForcesN,
                                                      double ayMps2) {
    const double rollMoment = totalMass(c) * ayMps2 * c.cgHeightM; // N*m about the roll axis at ground
    const std::array<double, 2> share{c.frontRollStiffnessFraction, 1.0 - c.frontRollStiffnessFraction};
    const std::array<double, 2> track{c.frontTrackM, c.rearTrackM};
    std::array<WheelNormalLoads, 2> out{};
    for (std::size_t a = 0; a < 2; ++a) {
        const double delta = rollMoment * share[a] / track[a];
        out[a].leftN = 0.5 * axleNormalForcesN[a] - delta;
        out[a].rightN = 0.5 * axleNormalForcesN[a] + delta;
    }
    return out;
}

ExtendedConfig assumedExtendedDemo(Powertrain powertrain) {
    if (powertrain != Powertrain::Combustion && powertrain != Powertrain::Electric) {
        throw std::invalid_argument(diagnostic("config", 0, "invalid factory powertrain"));
    }
    ExtendedConfig c; // Explicit opt-in; all inputs assumed, identity unfrozen.
    c.base = Config{};
    c.base.powertrain = powertrain;
    if (powertrain == Powertrain::Electric)
        c.frontDriveTorqueFraction = 0;
    return c;
}

ExtendedExperiment::ExtendedExperiment(ExtendedConfig config)
    : config_(config) {
    validate(config_);
    reset();
}

const ExtendedConfig& ExtendedExperiment::config() const {
    return config_;
}
ExtendedSnapshot ExtendedExperiment::snapshot() const {
    return current_;
}

void ExtendedExperiment::reset() {
    State initial{};
    initial[V] = config_.base.initialSpeedMps;
    initial[WF] = initial[WR] = initial[V] / config_.base.wheelRadiusM;
    initial[TF] = initial[TR] = config_.initialTireTemperatureK;
    initial[TE] = config_.initialEngineTemperatureK;
    const auto candidate = makeSnapshot(config_, initial, Control{}, 0, RunStatus::Ready, 0);
    current_ = candidate;
    acceptedSteps_ = 0;
    shiftRemainingS_ = 0;
    gearDwellS_ = 0;
    lateralState_ = {};
    headingRad_ = 0;
    lateralPositionM_ = 0;
    worldXPositionM_ = 0;
}

void ExtendedExperiment::start() {
    requireUsable(current_, "start");
    if (current_.motion.status == RunStatus::Ready || current_.motion.status == RunStatus::Paused)
        current_.motion.status = RunStatus::Running;
}

void ExtendedExperiment::pause() {
    requireUsable(current_, "pause");
    if (current_.motion.status == RunStatus::Running)
        current_.motion.status = RunStatus::Paused;
}

void ExtendedExperiment::step() {
    requireUsable(current_, "step");
    if (current_.motion.status == RunStatus::Completed)
        return;
    try {
        if (acceptedSteps_ >= maximumPublicSteps)
            fail("integrator", current_.motion.timeS,
                 "public accepted step limit reached");
        const double begin = current_.motion.timeS;
        const double end = std::min(config_.base.durationS,
                                    static_cast<double>(acceptedSteps_ + 1) * config_.base.stepS);
        if (!(end > begin))
            fail("integrator", begin, "public time grid cannot progress");
        const double publicH = end - begin;
        Control control{current_.gear, current_.shiftPhase, {current_.lateralVelocityMps, current_.headingRad}};
        double remaining = shiftRemainingS_;
        double dwell = gearDwellS_;
        // Rules only at accepted public boundaries; gear, dwell, phase and
        // their continuous trajectory remain candidate-local until commit.
        if (config_.base.powertrain == Powertrain::Combustion &&
            control.phase == ShiftPhase::Engaged && dwell >= 0.8) {
            const double rpm = current_.motion.shaftSpeedRadS *
                               (60.0 / (2.0 * std::numbers::pi));
            int next = control.gear;
            if (rpm > 5800 && next < static_cast<int>(config_.gearRatios.size()))
                ++next;
            else if (rpm < 1900 && next > 1)
                --next;
            if (next != control.gear) {
                control.gear = next;
                control.phase = ShiftPhase::TorqueCut;
                remaining = config_.shiftDurationS;
                dwell = 0;
            }
        }
        State y = unpack(current_);
        const double ceiling = microstepCeiling(config_);
        const double slices = std::ceil(publicH / ceiling);
        if (!std::isfinite(slices) || slices > maximumSubstepsPerStep) {
            fail("integrator", begin, "stiffness requires more than 100000 microsteps/public step");
        }
        const auto sliceCount = static_cast<std::size_t>(std::max(1.0, slices));
        double t = begin;
        std::size_t count = 0;
        unsigned stepWarnings = 0;
        for (std::size_t slice = 1; slice <= sliceCount; ++slice) {
            const double boundary = slice == sliceCount ? end : begin + publicH * (static_cast<double>(slice) / static_cast<double>(sliceCount));
            while (t < boundary) {
                double h = boundary - t;
                Trial candidate;
                bool accepted = false;
                bool stop = false;
                for (int retry = 0; retry < 40; ++retry) {
                    if (h <= 1e-12 || t + h == t)
                        fail("integrator", t,
                             "embedded error/domain event exhausted minimum microstep");
                    candidate = trial(config_, control, y, h, t, y[V] == 0);
                    stop = candidate.state[V] < 0 && y[V] > 0;
                    if (stop) {
                        // Locate the explicit unilateral stop event using pure
                        // signed trial continuation, then set its v=0 exactly.
                        // This is an event constraint, not hidden state clipping.
                        double lo = 0, hi = h;
                        for (int n = 0; n < 55; ++n) {
                            const double mid = 0.5 * lo + 0.5 * hi;
                            const auto root = trial(config_, control, y, mid, t, false);
                            if (root.state[V] > 0)
                                lo = mid;
                            else
                                hi = mid;
                        }
                        h = 0.5 * lo + 0.5 * hi;
                        candidate = trial(config_, control, y, h, t, false);
                        if (std::abs(candidate.state[V]) >
                            1e-10 * std::max(1.0, y[V]))
                            fail("domain", t, "stop root not resolved");
                    }
                    if (candidate.error <= 1 && (stop || candidate.state[V] >= 0) &&
                        candidate.state[WF] >= 0 && candidate.state[WR] >= 0) {
                        accepted = true;
                        break;
                    }
                    h *= 0.5; // Nothing, including quadratures or counters, committed.
                }
                if (!accepted)
                    fail("integrator", t, "40 embedded-error/domain retries exhausted");
                if (stop)
                    candidate.state[V] = 0; // Explicit resolved event, zero-work support.
                checkState(candidate.state, t + h);
                stepWarnings |= candidate.warnings; // accepted segment only
                y = candidate.state;
                t = h >= boundary - t ? boundary : t + h;
                if (++count > maximumSubstepsPerStep)
                    fail("integrator", t, "microstep count bound");
                // Fixed slice endpoints avoid accumulated-time slivers. Retries
                // and stop events split a slice without discarding its remainder.
            }
        }
        dwell += publicH;
        if (control.phase == ShiftPhase::TorqueCut) {
            remaining -= publicH;
            if (remaining <= 1e-12) {
                remaining = 0;
                control.phase = ShiftPhase::Engaged;
            }
        }
        if (count > std::numeric_limits<std::size_t>::max() - current_.internalSubsteps)
            fail("integrator", end, "accepted microstep counter overflow");
        const RunStatus status = end == config_.base.durationS ? RunStatus::Completed : (current_.motion.status == RunStatus::Running ? RunStatus::Running : RunStatus::Paused);
        // Linear lateral bicycle layer (B2): advanced once per accepted public
        // step with the end-of-step longitudinal speed. Crosswind enters as an
        // assumed side force at the CG (no moment arm). Deterministic; never
        // feeds back into the longitudinal DP5 states.
        const double lateralSpeed = y[V];
        // Trial values: member lateral/kinematic state is committed only after
        // the complete candidate snapshot exists (no partial commit on throw).
        auto lateralNext = lateralState_;
        double headingNext = headingRad_;
        double worldXNext = worldXPositionM_;
        double worldYNext = lateralPositionM_;
        MappedAeroStep aeroStep;
        if (config_.mappedAero) {
            aeroStep.intervalDefined = true;
            aeroStep.longitudinalHold = control.aeroHold;
            aeroStep.holdEndpoint = evaluate(config_, control, y, end, true).mappedAero;
            aeroStep.warnings = stepWarnings | aeroStep.holdEndpoint.warnings;
        }
        if (lateralSpeed >= lateral::minimumSpeedMps) {
            auto params = config_.lateralAssumed;
            params.massKg = totalMass(config_);
            const double sideForce = config_.mappedAero ? aeroStep.holdEndpoint.wrench.forceN[1] : 0.5 * density(config_) * config_.crossWindDragAreaM2 * config_.crossWindMps * std::abs(config_.crossWindMps);
            const double yawMoment = config_.mappedAero ? aeroStep.holdEndpoint.wrench.momentAtCgNm[2] : 0;
            lateralNext = lateral::advance(params, lateralState_, lateralSpeed,
                                           config_.steerAngleRad, publicH, {sideForce, yawMoment});
            if (config_.mappedAero) {
                aeroStep.lateralUnapplied = false;
                aeroStep.unappliedReason = 0;
                aeroStep.appliedY = sideForce;
                aeroStep.appliedMz = yawMoment;
            }
            headingNext += lateralNext.yawRateRadS * publicH;
            worldXNext += (lateralSpeed * std::cos(headingNext) -
                           lateralNext.lateralVelocityMps * std::sin(headingNext)) *
                          publicH;
            worldYNext += (lateralSpeed * std::sin(headingNext) +
                           lateralNext.lateralVelocityMps * std::cos(headingNext)) *
                          publicH;
        } else {
            aeroStep.unappliedReason = 1;
            // Below the lateral-layer speed floor the heading is frozen and the
            // accepted longitudinal displacement is projected on it.
            const double ds = y[X] - current_.motion.positionM;
            worldXNext += ds * std::cos(headingNext);
            worldYNext += ds * std::sin(headingNext);
        }
        // Below the floor the frozen internal lateral state is not published:
        // the committed path is straight, so published rates/ay/radius are 0.
        const bool lateralActive = lateralSpeed >= lateral::minimumSpeedMps;
        const auto lateralAcceleration =
            lateralActive ? (lateralNext.lateralVelocityMps - lateralState_.lateralVelocityMps) / publicH +
                                lateralSpeed * lateralNext.yawRateRadS
                          : 0.0;
        for (const double value : {lateralNext.lateralVelocityMps, lateralNext.yawRateRadS,
                                   headingNext, worldXNext, worldYNext, lateralAcceleration})
            if (!std::isfinite(value))
                fail("lateral", end, "non-finite candidate kinematics");
        // Publication re-evaluates the actual published vy/heading, not the hold.
        Control publication = control;
        if (config_.mappedAero)
            publication.aeroHold = {lateralActive ? lateralNext.lateralVelocityMps : 0.0, headingNext};
        auto candidate = makeSnapshot(config_, y, publication, end, status,
                                      current_.internalSubsteps + count);
        if (config_.mappedAero) {
            aeroStep.warnings |= candidate.mappedAero.warnings;
            candidate.mappedAeroStep = aeroStep;
        }
        candidate.lateralVelocityMps = lateralActive ? lateralNext.lateralVelocityMps : 0.0;
        candidate.yawRateRadS = lateralActive ? lateralNext.yawRateRadS : 0.0;
        candidate.lateralAccelerationMps2 = lateralAcceleration;
        candidate.headingRad = headingNext;
        candidate.lateralPositionM = worldYNext;
        candidate.worldXPositionM = worldXNext;
        candidate.steerAngleRad = config_.steerAngleRad;
        // Quasi-static lateral load split at the accepted endpoint (diagnostic;
        // does not feed tire forces, so no algebraic loop). Wheel lift is an
        // explicit out-of-domain failure before any state is committed.
        const auto wheels = quasiStaticWheelLoads(
            config_, {candidate.axles[0].normalForceN, candidate.axles[1].normalForceN},
            lateralAcceleration);
        for (std::size_t a = 0; a < 2; ++a) {
            if (!(wheels[a].leftN >= 0) || !(wheels[a].rightN >= 0)) {
                std::ostringstream detail;
                detail << std::setprecision(17) << (a == 0 ? "front" : "rear")
                       << " wheel lift (no rollover model): left=" << wheels[a].leftN
                       << " N right=" << wheels[a].rightN << " N ay=" << lateralAcceleration;
                fail("lateral_load_transfer", end, detail.str());
            }
            candidate.axles[a].leftNormalForceN = wheels[a].leftN;
            candidate.axles[a].rightNormalForceN = wheels[a].rightN;
        }
        candidate.pathRadiusM = std::abs(candidate.yawRateRadS) > 1e-9 ? lateralSpeed / candidate.yawRateRadS : 0.0;
        // Atomic logical commit of complete state + energy + discrete events.
        current_ = candidate;
        lateralState_ = lateralNext;
        headingRad_ = headingNext;
        worldXPositionM_ = worldXNext;
        lateralPositionM_ = worldYNext;
        shiftRemainingS_ = remaining;
        gearDwellS_ = dwell;
        ++acceptedSteps_;
    } catch (const std::domain_error&) {
        current_.motion.status = RunStatus::Failed;
        throw;
    } catch (const std::invalid_argument&) {
        current_.motion.status = RunStatus::Failed;
        throw;
    } catch (const std::runtime_error&) {
        current_.motion.status = RunStatus::Failed; // Last accepted data retained.
        throw;
    }
}

void ExtendedExperiment::advance(std::size_t steps) {
    requireUsable(current_, "advance");
    if (steps > maximumPublicSteps) {
        throw std::invalid_argument(diagnostic("lifecycle", current_.motion.timeS,
                                               "advance count exceeds 36000000"));
    }
    for (std::size_t i = 0; i < steps && current_.motion.status != RunStatus::Completed; ++i)
        step();
}

} // namespace vehicle
