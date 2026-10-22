#include "vehicle/extended.hpp"
#include "vehicle/road.hpp"
#include "vehicle/detail/contact_load.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <limits>
#include <numbers>
#include <sstream>
#include <stdexcept>
#include <string>
#include <type_traits>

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

double roadFactor(RoadCondition road);
void checkAxleContact(const std::array<double, 2>& loads, double time, const char* phase) {
    for (double load : loads)
        if (!(std::isfinite(load) && load > 0))
            fail("contact_load", time, std::string("NonPositiveAxleLoad: ") + phase);
}
void checkWheelContact(const std::array<WheelNormalLoads, 2>& loads, double time, const char* phase) {
    for (std::size_t a = 0; a < loads.size(); ++a) {
        const auto& wheel = loads[a];
        if (!(std::isfinite(wheel.leftN) && std::isfinite(wheel.rightN) && wheel.leftN > 0 && wheel.rightN > 0)) {
            std::ostringstream detail;
            detail << std::setprecision(17) << "NonPositiveWheelLoad: " << (a == 0 ? "front" : "rear")
                   << " wheel lift (no rollover model): " << phase << " left=" << wheel.leftN << " N right=" << wheel.rightN << " N";
            if (!std::isfinite(wheel.leftN) || !std::isfinite(wheel.rightN))
                detail << " non-finite contact";
            fail("lateral_load_transfer", time, detail.str());
        }
    }
}
void checkStaticGradeLoads(double mass, double grade, double height, double wheelbase, double fraction, double time) {
    if (grade == 0)
        return;
    const ConstantGradeRoad road(grade);
    const double normal = mass * g * road.cosAngle();
    const double transfer = mass * g * road.sinAngle() * height / wheelbase;
    const double front = normal * fraction - transfer;
    const double rear = normal * (1 - fraction) + transfer;
    if (!(std::isfinite(front) && std::isfinite(rear) && front > 0 && rear > 0))
        fail("road_contact", time, "NonPositiveAxleLoad: static grade loads");
}
double configurationLoadDerivativeLower(const ExtendedConfig& c) {
    namespace ub = detail::bound;
    const double feedback = ub::mul(2, ub::mul(ub::div(c.cgHeightM, c.wheelbaseM),
                                               ub::mul(c.base.frictionCoefficient, roadFactor(c.road))));
    if (!(feedback < 1))
        throw std::invalid_argument(diagnostic("contact_load", 0, "LoadUniquenessNotProven: configuration bound"));
    return ub::difference(1, feedback);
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
    (void)ConstantGradeRoad(b.roadGrade);
    if (b.roadGrade != 0 && (c.steerAngleRad != 0 || c.crossWindMps != 0 || c.mappedAero))
        throw std::invalid_argument("extended nonzero roadGrade requires steerAngleRad=0, crossWindMps=0 and no mappedAero (DES-011)");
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
    // Preserve the existing grade-domain diagnostic before the new sufficient
    // uniqueness proof. Both reject before a configuration can be published.
    checkStaticGradeLoads(b.massKg + c.payloadKg, b.roadGrade, c.cgHeightM, c.wheelbaseM, c.frontStaticLoadFraction, 0);
    (void)configurationLoadDerivativeLower(c);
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
    FUEL,
    ACCESSORY,
    TRANSMISSIONLOSS,
    SHAFTWORK,
    ENGINEWORK,
    REARNETWORK,
    N
};
using State = std::array<double, N>;

const ExtendedConfig& common(const ExtendedConfig& c) {
    return c;
}
const DynamicChassis& common(const DynamicFuelConfig& c) {
    return c.chassis;
}
const std::optional<MappedAeroConfig>& mapped(const ExtendedConfig& c) {
    return c.mappedAero;
}
const std::optional<MappedAeroConfig>& mapped(const DynamicChassis&) {
    static const std::optional<MappedAeroConfig> absent;
    return absent;
}
double roof(const ExtendedConfig& c) {
    return c.roofDragAreaM2;
}
double roof(const DynamicChassis&) {
    return 0;
} // explicitly unsupported topology
double roadGrip(const ExtendedConfig& c);
double roadGrip(const DynamicChassis&) {
    return 1;
} // explicit mu, no demo road scaling
double frontFraction(const ExtendedConfig& c) {
    return c.frontDriveTorqueFraction;
}
double frontFraction(const DynamicChassis&) {
    return 0;
}
lateral::Parameters lateralParameters(const ExtendedConfig& c) {
    return c.lateralAssumed;
}
lateral::Parameters lateralParameters(const DynamicChassis& c) {
    return c.lateralAssumed.parameters();
}

void checkCompact(const DynamicFuelConfig& c, const State& y, double t) {
    const auto& n = c.numerics;
    for (const auto& [index, domain] : {std::pair{V, n.speedMps}, {WF, n.frontOmegaRadS}, {WR, n.rearOmegaRadS}, {TF, n.tireTemperatureK}, {TR, n.tireTemperatureK}})
        if (!(y[index] >= domain.lo && y[index] <= domain.hi))
            fail("dynamic_domain", t, "CompactDomainOutOfRange");
}

rwd::FuelBridgeEvaluation dynamicPorts(const DynamicFuelConfig& c, const rwd::RwdFuelBridge& bridge,
                                       const State& y, double t) {
    checkCompact(c, y, t);
    const auto& m = bridge.mechanicalModel().definition();
    const double G = m.gearRatio.value * m.finalDriveRatio.value;
    const double omega = G * y[WR];
    if (!(omega > c.fuelModel.idleSpeedRadS->value))
        fail("dynamic_coupling", t, "FixedForwardCoupledStrictlyAboveIdle");
    const double net = evaluateNetMechanicalMap(c.mechanicalMap, omega, c.chassis.base.throttle, y[TE]);
    const double parasite = c.accessory.powerW / omega;
    if (!std::isfinite(parasite) || (c.accessory.powerW != 0 && parasite == 0))
        fail("dynamic_ports", t, "UnrepresentableAccessoryTorque");
    const double shaft = net - parasite;
    if ((parasite != 0 && shaft == net) || (net != 0 && shaft == -parasite))
        fail("dynamic_ports", t, "LostAccessoryOrNetTorque");
    // These are parameter-dependent numerical outputs. Retain each original
    // source rather than inventing measured instantaneous operating points.
    auto operating = c.mechanicalMap.source;
    operating.provenance = fuel::Provenance::Estimated;
    operating.sourceReference = "parameter-dependent numerical derivation; " + operating.sourceReference;
    operating.siUnits = "s;rad/s;N*m;K";
    auto speed = operating;
    speed.siUnits = "rad/s";
    auto torque = operating;
    torque.siUnits = "N*m";
    auto out = bridge.evaluate({{{y[WR], std::move(speed)}, rwd::ShaftTorque{shaft, std::move(torque)}},
                                t,
                                y[TE],
                                c.mode,
                                std::move(operating),
                                c.accessory,
                                c.dfcoControl});
    const auto* fuel = std::get_if<fuel::AvailableFuel>(&out.fuel);
    if (!fuel)
        fail("dynamic_fuel", t, "UnavailableFuel reason=" + std::to_string(static_cast<int>(std::get<fuel::UnavailableFuel>(out.fuel).reason)));
    const double expected = net * omega;
    if (!std::isfinite(expected) || (net != 0 && expected == 0) ||
        std::abs(expected - fuel->enginePowerW) / std::max(1.0, std::abs(expected)) > 1e-10)
        fail("dynamic_ports", t, "NetMechanicalEnginePowerIdentity");
    return out;
}

struct Control {
    int gear = 1;
    ShiftPhase phase = ShiftPhase::Engaged;
    AeroKinematics aeroHold;
};

double totalMass(const ExtendedConfig& c) {
    return c.base.massKg + c.payloadKg;
}
double totalMass(const DynamicChassis& c) {
    return c.base.massKg;
}

template <class C>
double density(const C& c) {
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
double roadGrip(const ExtendedConfig& c) {
    return roadFactor(c.road);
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

template <class C>
double modelGrade(const C& model) {
    if constexpr (std::is_same_v<C, DynamicFuelConfig>)
        return 0;
    else
        return model.base.roadGrade;
}

template <class C>
Evaluation evaluate(const C& model, const Control& control,
                    const State& y, double time, bool supportAtRest,
                    const rwd::RwdFuelBridge* bridge = nullptr) {
    const auto& c = common(model);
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
    if (mapped(c)) {
        try {
            e.mappedAero = evaluateMappedAero(*mapped(c), y[V], control.aeroHold,
                                              b.windMps, c.crossWindMps, density(c));
        } catch (const std::domain_error& error) {
            throw std::domain_error(diagnostic("aeromap", time, error.what()));
        }
        e.aero = e.mappedAero.wrench.forceN[0];
    } else {
        e.aero = -0.5 * density(c) * (b.dragAreaM2 + roof(c)) *
                 relative * std::abs(relative);
    }
    const std::array<double, 2> fractions{frontFraction(c), 1 - frontFraction(c)};
    double torque = 0;
    if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
        const auto ports = dynamicPorts(model, *bridge, y, time);
        const auto& p = ports.mechanical;
        e.shaftOmega = p.shaftOmegaRadS;
        torque = std::max(p.rearTorqueNm, 0.0);
        e.engineBrakeTorque = std::max(-p.rearTorqueNm, 0.0);
        d[FUEL] = std::get<fuel::AvailableFuel>(ports.fuel).fuelRateKgS;
        d[ACCESSORY] = model.accessory.powerW;
        d[TRANSMISSIONLOSS] = p.lossPowerW;
        d[SHAFTWORK] = p.shaftPowerW;
        d[ENGINEWORK] = std::get<fuel::AvailableFuel>(ports.fuel).enginePowerW;
        d[REARNETWORK] = p.rearPowerW;
    } else {
        const double gearing = ratio(c, control);
        const bool ice = b.powertrain == Powertrain::Combustion;
        const double coupledWheelOmega = fractions[0] * y[WF] + fractions[1] * y[WR];
        // Ideal algebraic coupling is power-conjugate to the fixed torque split.
        // Idle-floor lookup/heat is a separate assumed surrogate, not delivered
        // shaft power or a dynamically modeled slipping clutch/center differential.
        e.shaftOmega = coupledWheelOmega * gearing;
        const double engineOmega = std::max(idleOmega, e.shaftOmega);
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
    }
    e.driveTorque = torque; // Never reserve/cap a second friction budget.
    // Body X/Z, N: contact forces act at the ground; aero and gravity act
    // at CG. Their translation terms below have no pitch arm in this balance.
    const ConstantGradeRoad road(modelGrade(model));
    const double gravityT = -mass * g * road.sinAngle();
    const double normal = mass * g * road.cosAngle();
    checkStaticGradeLoads(mass, modelGrade(model), c.cgHeightM, c.wheelbaseM, c.frontStaticLoadFraction, time);
    detail::ContactLoadInput input{normal, c.frontStaticLoadFraction, c.cgHeightM / c.wheelbaseM, c.tireStiffnessN, {}, {}};
    for (std::size_t a = 0; a < 2; ++a) {
        const double offset = (y[a == 0 ? TF : TR] - c.tireGripOptimalTemperatureK) / 45.0;
        input.friction[a] = b.frictionCoefficient * roadGrip(c) * (.45 + .55 * std::exp(-offset * offset));
        input.slip[a] = (r * y[a == 0 ? WF : WR] - y[V]) / std::max(std::abs(y[V]), c.slipRegularizationMps);
    }
    detail::ContactLoadRoot root{};
    try {
        double tolerance = 1e-13;
        if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
            // Bound algebraic force error to a small part of each integration
            // budget. Tight requests that binary64 cannot resolve fail below.
            const double passive = b.brake * b.frictionCoefficient + b.rollingCoefficient * 240000 / c.tirePressurePa;
            const double forceScale = normal * (input.friction[0] + input.friction[1] + 2 * passive);
            const double transportSpeed = std::max({1.0, std::abs(y[V]), r * std::abs(y[WF]), r * std::abs(y[WR]),
                                                    std::abs(r * y[WF] - y[V]), std::abs(r * y[WR] - y[V])});
            tolerance = std::min({tolerance, model.numerics.relativeTolerance * .001,
                                  model.numerics.workAtolJ * .001 / (forceScale * transportSpeed * b.stepS)});
        }
        root = detail::solveContactLoad(input, tolerance);
    } catch (const std::exception& error) {
        if (std::string_view(error.what()).starts_with("NoPositiveLoadRoot") ||
            std::string_view(error.what()).starts_with("LoadNonFinite"))
            fail("contact_load", time, std::string("NonPositiveAxleLoad: ") + error.what());
        fail("contact_load", time, error.what());
    }
    const double frontLoad = root.frontN, rearLoad = root.rearN;
    checkAxleContact({frontLoad, rearLoad}, time, "DP/evaluate");
    const std::array<WheelNormalLoads, 2> halves{{{.5 * frontLoad, .5 * frontLoad}, {.5 * rearLoad, .5 * rearLoad}}};
    checkWheelContact(halves, time, "DP/evaluate half-load");
    for (std::size_t a = 0; a < 2; ++a) {
        const std::size_t wi = a == 0 ? WF : WR;
        const std::size_t ai = a == 0 ? AF : AR;
        const std::size_t ti = a == 0 ? TF : TR;
        auto& s = e.axles[a];
        s.wheelSpeedRadS = y[wi];
        s.wheelAngleRad = y[ai];
        s.tireTemperatureK = y[ti];
        s.normalForceN = a == 0 ? frontLoad : rearLoad;
        s.leftNormalForceN = halves[a].leftN;
        s.rightNormalForceN = halves[a].rightN;
        s.slipVelocityMps = r * y[wi] - y[V];
        s.slipRatio = s.slipVelocityMps /
                      std::max(std::abs(y[V]), c.slipRegularizationMps);
        const double temperatureOffset = (y[ti] - c.tireGripOptimalTemperatureK) / 45.0;
        // Smooth cold/hot grip in (0.45,1], a demo envelope, not tire data.
        const double grip = 0.45 + 0.55 *
                                       std::exp(-temperatureOffset * temperatureOffset);
        s.effectiveFriction = b.frictionCoefficient * roadGrip(c) * grip;
        const double limit = s.effectiveFriction * s.normalForceN;
        if (!(std::isfinite(limit) && limit > 0))
            fail("contact_load", time, "LoadNonFinite: force envelope");
        s.longitudinalForceN = limit * std::tanh(c.tireStiffnessN * s.slipRatio / limit);
        s.slipPowerW = s.slipVelocityMps * s.longitudinalForceN;
        // Passive torques are signed resistance magnitudes, bounded and zero
        // at omega=0. They oppose BOTH signs without explicit Euler clamping.
        const double sign = std::tanh(r * y[wi] / passiveVelocityMps);
        s.brakeTorqueNm = b.brake * b.frictionCoefficient * roadGrip(c) *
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
                       e.axles[1].longitudinalForceN + e.aero + gravityT;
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
    bool negativeIncrement = false;
    DynamicStageAudit audit{};
};

// Dormand-Prince 5(4), with embedded local error control and a conservative
// stiffness-derived fixed ceiling. Every retry starts from the same state.
template <class C>
Trial trial(const C& c, const Control& control, const State& y,
            double h, double t, bool support, const rwd::RwdFuelBridge* bridge = nullptr) {
    std::array<State, 7> k{};
    Trial result;
    const auto first = evaluate(c, control, y, t, support, bridge);
    k[0] = first.derivative;
    result.warnings |= first.mappedAero.warnings;
    const auto audit = [&](std::size_t j, const State& z, const Evaluation& e, double time) {
        if constexpr (std::is_same_v<C, DynamicFuelConfig>)
            result.audit.stages[j] = {time, z[V], z[WR], e.derivative[FUEL], {e.derivative[FUEL], e.derivative[ACCESSORY], e.derivative[TRANSMISSIONLOSS], e.derivative[SHAFTWORK], e.derivative[ENGINEWORK], e.derivative[REARNETWORK]}};
    };
    audit(0, y, first, t);
    const auto stage = [&](std::size_t n, double fraction,
                           const std::array<double, 7>& weights) {
        State z = y;
        for (std::size_t i = 0; i < N; ++i) {
            double sum = 0;
            for (std::size_t j = 0; j < n; ++j)
                sum += weights[j] * k[j][i];
            z[i] += h * sum;
        }
        const auto evaluated = evaluate(c, control, z, t + fraction * h, support, bridge);
        k[n] = evaluated.derivative;
        result.warnings |= evaluated.mappedAero.warnings;
        audit(n, z, evaluated, t + fraction * h);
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
        if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
            const double increment = h * sum;
            if (!std::isfinite(sum) || !std::isfinite(error) || !std::isfinite(h * error) ||
                !std::isfinite(increment) || !std::isfinite(result.state[i]) ||
                (sum != 0 && increment == 0) || (increment != 0 && result.state[i] == y[i]))
                fail("dynamic_quadrature", t, "NonFiniteOrLostIncrement");
            if (i == FUEL || i == ACCESSORY || i == TRANSMISSIONLOSS || i == SOURCE ||
                i == SLIP || i == BRAKE || i == ROLL || i == ENGINEBRAKE || i == TIREHEAT)
                result.negativeIncrement |= increment < 0;
            if (i >= FUEL) {
                double low = 0;
                for (std::size_t j = 0; j < 7; ++j)
                    low += fourth[j] * k[j][i];
                result.audit.fifthIncrement[i - FUEL] = increment;
                result.audit.fourthIncrement[i - FUEL] = h * low;
                const double atol = i == FUEL ? c.numerics.fuelAtolKg : c.numerics.workAtolJ;
                const double scale = atol + c.numerics.relativeTolerance *
                                                std::max(std::abs(result.state[i]), std::abs(y[i] + h * low));
                if (!std::isfinite(scale) || !std::isfinite(h * low) || !std::isfinite(h * error))
                    fail("dynamic_error", t, "NonFiniteEmbeddedScale");
                result.error = std::max(result.error, std::abs(h * error) / scale);
                continue;
            }
        }
        const double atol = i >= SOURCE ? 1e-5 : (i == TF || i == TR || i == TE ? 1e-7 : 1e-9);
        const double scale = atol + 1e-8 * std::max(std::abs(y[i]), std::abs(result.state[i]));
        if constexpr (std::is_same_v<C, DynamicFuelConfig>)
            if (!std::isfinite(scale))
                fail("dynamic_error", t, "NonFiniteEmbeddedScale");
        result.error = std::max(result.error, std::abs(h * error) / scale);
    }
    if (!std::isfinite(result.error))
        fail("integrator", t, "non-finite embedded error");
    result.audit.beginS = t;
    result.audit.hS = h;
    result.audit.error = result.error;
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
    // DES-030 sufficient feedback amplification, a microstep heuristic rather
    // than a proof that the nonlinear DP54 spectrum lies in its stability region.
    namespace ub = detail::bound;
    // Fewer than 64 nonnegative elementary operations form rate above. The
    // gamma_64 roundoff envelope is smaller than 128*epsilon; rho is the same
    // frozen library value as in the RHS. This does not bound mapped-aero slopes.
    const double rateEnvelope = ub::mul(rate, 1 + 128 * std::numeric_limits<double>::epsilon());
    const double amplifiedRate = ub::div(rateEnvelope, configurationLoadDerivativeLower(c));
    return std::min(c.base.stepS, ub::lower(.8 / amplifiedRate));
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

template <class C>
ExtendedSnapshot makeSnapshot(const C& model, const State& y,
                              const Control& control, double t, RunStatus status,
                              std::size_t substeps, const rwd::RwdFuelBridge* bridge = nullptr) {
    const auto& c = common(model);
    checkState(y, t);
    const Evaluation e = evaluate(model, control, y, t, true, bridge);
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
    const ConstantGradeRoad road(modelGrade(model));
    m.normalForceN = totalMass(c) * g * road.cosAngle();
    m.gravityForceN = -totalMass(c) * g;
    m.roadGrade = road.grade();
    m.roadAngleRad = road.angleRad();
    m.gravityAlongRoadForceN = -totalMass(c) * g * road.sinAngle();
    m.domainReactionN = e.reaction;
    const auto world = road.point(y[X], c.cgHeightM);
    m.worldXPositionM = world[0];
    m.worldZPositionM = world[2];
    m.potentialEnergyJ = totalMass(c) * g * y[X] * road.sinAngle();
    m.shaftSpeedRadS = e.shaftOmega;
    if constexpr (std::is_same_v<C, DynamicFuelConfig>)
        m.shaftTorqueNm = dynamicPorts(model, *bridge, y, t).mechanical.shaftTorqueNm;
    else
        m.shaftTorqueNm = e.driveTorque / ratio(c, control);
    m.wheelAngleRad = y[AR]; // Rear display channel, NOT position/R.
    m.mechanicalPowerW = e.derivative[SOURCE];
    m.kineticEnergyJ = 0.5 * totalMass(c) * y[V] * y[V]; // Translation only.
    m.workJ = y[SOURCE] + y[AERO];                       // Signed external mechanical work.
    m.dissipatedEnergyJ = y[SLIP] + y[BRAKE] + y[ROLL] + y[ENGINEBRAKE];
    m.status = status;
    s.axles = e.axles;
    // Strictly positive longitudinal half-loads come from evaluate. step()
    // subsequently checks lateral stages and the published diagnostic split.
    s.relativeAirSpeedMps = y[V] - c.base.windMps;
    if (mapped(c)) {
        s.mappedAero = e.mappedAero;
        s.relativeAirSpeedMps = e.mappedAero.speedMps;
        s.mappedAeroStep.warnings = e.mappedAero.warnings;
    }
    s.airDensityKgM3 = density(c);
    s.gear = control.gear;
    if constexpr (std::is_same_v<C, DynamicFuelConfig>)
        s.gearIndexApplicable = false;
    s.shiftPhase = control.phase;
    s.boostFraction = y[BOOST];
    s.engineTemperatureK = y[TE]; // EV: unchanged placeholder; no engine semantics.
    if constexpr (std::is_same_v<C, DynamicFuelConfig>)
        s.engineThermalAndBoostSupported = false;
    s.engineHeatInputW = e.engineInput;
    s.engineCoolingW = e.engineCooling;
    s.engineTorqueFactor = e.engineFactor;
    s.sourcePowerW = e.derivative[SOURCE];
    s.driveTorqueNm = e.driveTorque;
    s.engineBrakeTorqueNm = e.engineBrakeTorque;
    s.frontDriveTorqueFraction = frontFraction(c);
    s.slipEnergyJ = y[SLIP];
    s.brakeEnergyJ = y[BRAKE];
    s.rollingEnergyJ = y[ROLL];
    s.engineBrakeEnergyJ = y[ENGINEBRAKE];
    s.aeroWorkJ = y[AERO];
    s.sourceWorkJ = y[SOURCE];
    s.wheelKineticEnergyJ = 0.5 * c.wheelInertiaKgM2 *
                            (y[WF] * y[WF] + y[WR] * y[WR]);
    double initialK = 0;
    if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
        const auto& i = model.initial;
        initialK = .5 * totalMass(c) * i.speedMps * i.speedMps +
                   .5 * c.wheelInertiaKgM2 * (i.frontOmegaRadS * i.frontOmegaRadS + i.rearOmegaRadS * i.rearOmegaRadS);
    } else {
        const double initialWheel = c.base.initialSpeedMps / c.base.wheelRadiusM;
        initialK = 0.5 * totalMass(c) * c.base.initialSpeedMps *
                       c.base.initialSpeedMps +
                   c.wheelInertiaKgM2 * initialWheel * initialWheel;
    }
    s.mechanicalEnergyResidualJ = m.kineticEnergyJ + s.wheelKineticEnergyJ -
                                  initialK - m.workJ + m.dissipatedEnergyJ + m.potentialEnergyJ;
    m.energyResidualJ = s.mechanicalEnergyResidualJ; // Includes wheel K, unlike legacy.
    s.tireHeatInputJ = y[TIREHEAT];
    s.tireCoolingJ = y[TIRECOOL];
    s.engineHeatInputJ = y[ENGINEHEAT];
    s.engineCoolingJ = y[ENGINECOOL];
    if constexpr (std::is_same_v<C, DynamicFuelConfig>)
        s.thermalEnergyResidualJ = c.tireHeatCapacityJPerK *
                                       (y[TF] + y[TR] - model.initial.frontTemperatureK - model.initial.rearTemperatureK) -
                                   y[TIREHEAT] + y[TIRECOOL];
    else
        s.thermalEnergyResidualJ = c.tireHeatCapacityJPerK *
                                       (y[TF] + y[TR] - 2 * c.initialTireTemperatureK) +
                                   c.engineHeatCapacityJPerK * (y[TE] - c.initialEngineTemperatureK) -
                                   y[TIREHEAT] + y[TIRECOOL] - y[ENGINEHEAT] + y[ENGINECOOL];
    s.domainReactionN = e.reaction;
    s.internalSubsteps = substeps; // Cumulative accepted microsegments only.
    for (const double value : {m.driveForceN, m.kineticEnergyJ, m.workJ,
                               m.dissipatedEnergyJ, m.worldXPositionM, m.worldZPositionM, m.roadAngleRad, m.potentialEnergyJ, m.gravityAlongRoadForceN, s.wheelKineticEnergyJ, s.mechanicalEnergyResidualJ,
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

template <class C>
std::array<WheelNormalLoads, 2> wheelLoadsFromMoment(const C& c,
                                                     const std::array<double, 2>& axleNormalForcesN,
                                                     double rollMoment) {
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
template <class C>
std::array<WheelNormalLoads, 2> wheelLoads(const C& c,
                                           const std::array<double, 2>& loads, double ay) {
    return wheelLoadsFromMoment(c, loads, totalMass(c) * ay * c.cgHeightM);
}
std::array<WheelNormalLoads, 2> quasiStaticWheelLoads(const ExtendedConfig& c,
                                                      const std::array<double, 2>& loads, double ay) {
    return wheelLoads(c, loads, ay);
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
    if (config_->base.roadGrade == 0)
        config_->base.roadGrade = 0; // DES-011 canonical negative-zero input.
    validate(*config_);
    reset();
}

ExtendedExperiment::ExtendedExperiment(DynamicFuelConfig config) {
    bound_ = validateDynamicFuel(config);
    dynamic_ = std::make_shared<const DynamicFuelConfig>(std::move(config));
    bridge_.emplace(rwd::FixedRwdModel(dynamic_->transmission), fuel::FuelModel(dynamic_->fuelModel));
    reset();
}

const ExtendedConfig& ExtendedExperiment::config() const {
    if (!config_)
        throw std::logic_error("dynamic fuel: DemoConfigNotAvailable; old export unsupported");
    return *config_;
}
const DynamicFuelConfig& ExtendedExperiment::dynamicConfig() const {
    if (!dynamic_)
        throw std::logic_error("dynamic fuel: NotSelected");
    return *dynamic_;
}
ExtendedSnapshot ExtendedExperiment::snapshot() const {
    return current_;
}

void ExtendedExperiment::reset() {
    if (dynamic_)
        resetPolicy(*dynamic_);
    else
        resetPolicy(*config_);
}
template <class C>
void ExtendedExperiment::resetPolicy(const C& model) {
    const auto& c = common(model);
    State initial{};
    Control control{};
    auto lateralInitial = lateral::State{};
    double heading = 0, worldX = 0, worldY = 0;
    if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
        const auto& i = model.initial;
        initial[X] = i.positionM;
        initial[V] = i.speedMps;
        initial[WF] = i.frontOmegaRadS;
        initial[WR] = i.rearOmegaRadS;
        initial[AF] = i.frontAngleRad;
        initial[AR] = i.rearAngleRad;
        initial[TF] = i.frontTemperatureK;
        initial[TR] = i.rearTemperatureK;
        initial[TE] = i.engineMapTemperatureK;
        lateralInitial = i.lateral;
        heading = i.headingRad;
        worldX = i.worldXM;
        worldY = i.worldYM;
    } else {
        initial[V] = c.base.initialSpeedMps;
        initial[WF] = initial[WR] = initial[V] / c.base.wheelRadiusM;
        initial[TF] = initial[TR] = c.initialTireTemperatureK;
        initial[TE] = c.initialEngineTemperatureK;
    }
    auto candidate = makeSnapshot(model, initial, control, 0, RunStatus::Ready, 0,
                                  bridge_ ? &*bridge_ : nullptr);
    if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
        auto fuel = std::make_shared<DynamicFuelAvailable>(DynamicFuelAvailable{
            dynamicPorts(model, *bridge_, initial, 0), model.inventory.fuelKg, model.inventory.fuelKg, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, DynamicCoverage::NotStarted, bound_, dynamic_, {}});
        candidate.fuel = std::shared_ptr<const DynamicFuelAvailable>(std::move(fuel));
        candidate.lateralVelocityMps = lateralInitial.lateralVelocityMps;
        candidate.yawRateRadS = lateralInitial.yawRateRadS;
        candidate.headingRad = heading;
        candidate.worldXPositionM = worldX;
        candidate.lateralPositionM = worldY;
        candidate.steerAngleRad = c.steerAngleRad;
    }
    if (modelGrade(model) != 0) {
        candidate.worldXPositionM = worldX = candidate.motion.worldXPositionM;
    }
    candidate.motion.worldXPositionM = candidate.worldXPositionM;
    checkAxleContact({candidate.axles[0].normalForceN, candidate.axles[1].normalForceN}, 0, "initialization/reset");
    checkWheelContact({{{candidate.axles[0].leftNormalForceN, candidate.axles[0].rightNormalForceN},
                        {candidate.axles[1].leftNormalForceN, candidate.axles[1].rightNormalForceN}}},
                      0, "initialization/reset");
    static_assert(std::is_nothrow_move_assignable_v<ExtendedSnapshot>);
    current_ = std::move(candidate);
    acceptedSteps_ = 0;
    shiftRemainingS_ = 0;
    gearDwellS_ = 0;
    lateralState_ = lateralInitial;
    headingRad_ = heading;
    lateralPositionM_ = worldY;
    worldXPositionM_ = worldX;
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
    if (dynamic_)
        stepPolicy(*dynamic_);
    else
        stepPolicy(*config_);
}
template <class C>
void ExtendedExperiment::stepPolicy(const C& model) {
    const auto& c = common(model);
    const auto* bridge = bridge_ ? &*bridge_ : nullptr;
    requireUsable(current_, "step");
    if (current_.motion.status == RunStatus::Completed)
        return;
    try {
        if (acceptedSteps_ >= maximumPublicSteps)
            fail("integrator", current_.motion.timeS,
                 "public accepted step limit reached");
        const double begin = current_.motion.timeS;
        const double end = std::min(c.base.durationS,
                                    static_cast<double>(acceptedSteps_ + 1) * c.base.stepS);
        if (!(end > begin))
            fail("integrator", begin, "TimeCannotProgress: public time grid cannot progress");
        const double publicH = end - begin;
        Control control{current_.gear, current_.shiftPhase, {current_.lateralVelocityMps, current_.headingRad}};
        double remaining = shiftRemainingS_;
        double dwell = gearDwellS_;
        // Rules only at accepted public boundaries; gear, dwell, phase and
        // their continuous trajectory remain candidate-local until commit.
        if constexpr (std::is_same_v<C, ExtendedConfig>) {
            if (c.base.powertrain == Powertrain::Combustion &&
                control.phase == ShiftPhase::Engaged && dwell >= 0.8) {
                const double rpm = current_.motion.shaftSpeedRadS *
                                   (60.0 / (2.0 * std::numbers::pi));
                int next = control.gear;
                if (rpm > 5800 && next < static_cast<int>(c.gearRatios.size()))
                    ++next;
                else if (rpm < 1900 && next > 1)
                    --next;
                if (next != control.gear) {
                    control.gear = next;
                    control.phase = ShiftPhase::TorqueCut;
                    remaining = c.shiftDurationS;
                    dwell = 0;
                }
            }
        }
        State y = unpack(current_);
        double ceiling = 0;
        if constexpr (std::is_same_v<C, DynamicFuelConfig>)
            ceiling = bound_.maxStepS;
        else
            ceiling = microstepCeiling(c);
        const double slices = std::ceil(publicH / ceiling);
        if (!std::isfinite(slices) || slices > maximumSubstepsPerStep) {
            fail("integrator", begin, "stiffness requires more than 100000 microsteps/public step");
        }
        const auto sliceCount = static_cast<std::size_t>(std::max(1.0, slices));
        double t = begin;
        std::size_t count = 0;
        unsigned stepWarnings = 0;
        std::vector<DynamicStageAudit> audits;
        std::uint64_t rejected = 0, evaluations = 0;
        double minimumStep = std::numeric_limits<double>::infinity();
        for (std::size_t slice = 1; slice <= sliceCount; ++slice) {
            const double boundary = slice == sliceCount ? end : begin + publicH * (static_cast<double>(slice) / static_cast<double>(sliceCount));
            while (t < boundary) {
                double h = boundary - t;
                Trial candidate;
                bool accepted = false;
                bool stop = false;
                for (int retry = 0; retry < 40; ++retry) {
                    if (!(std::isfinite(h) && h > 0 && t + h > t && t + h <= boundary))
                        fail("integrator", t,
                             "StepExhaustion: microstep cannot advance within its boundary");
                    candidate = trial(model, control, y, h, t, y[V] == 0, bridge);
                    if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
                        // Inventory failure is not an accuracy retry. Even a
                        // b5 candidate with error>1 must not shrink past stock
                        // exhaustion and hide it behind a different trial.
                        const auto& old = *std::get<std::shared_ptr<const DynamicFuelAvailable>>(current_.fuel);
                        if (candidate.state[FUEL] > old.remainingFuelKg)
                            fail("dynamic_inventory", t + h, "InsufficientFuelStock");
                        evaluations += 7;
                        if (model.numerics.captureStageAudit)
                            audits.push_back(candidate.audit);
                    }
                    stop = candidate.state[V] < 0 && y[V] > 0;
                    if constexpr (std::is_same_v<C, ExtendedConfig>) {
                        if (stop) {
                            // Locate the explicit unilateral stop event using pure
                            // signed trial continuation, then set its v=0 exactly.
                            // This is an event constraint, not hidden state clipping.
                            double lo = 0, hi = h;
                            bool resolved = false;
                            for (int n = 0; n < 55; ++n) {
                                const double mid = 0.5 * lo + 0.5 * hi;
                                if (!(mid > lo && mid < hi && t + mid > t))
                                    fail("integrator", t, "StepExhaustion: stop event time cannot progress");
                                const auto root = trial(model, control, y, mid, t, false, bridge);
                                if (root.state[V] > 0)
                                    lo = mid;
                                else
                                    hi = mid;
                                if (root.state[V] == 0 ||
                                    (lo > 0 && std::abs(root.state[V]) <= 1e-10 * std::max(1.0, y[V]))) {
                                    h = mid;
                                    candidate = root;
                                    resolved = true;
                                    break;
                                }
                            }
                            if (!resolved)
                                fail("integrator", t, "StepExhaustion: 55 stop-event trials exhausted");
                        }
                    }
                    if (candidate.error <= 1 && !candidate.negativeIncrement &&
                        (stop || candidate.state[V] >= 0) &&
                        candidate.state[WF] >= 0 && candidate.state[WR] >= 0) {
                        accepted = true;
                        if constexpr (std::is_same_v<C, DynamicFuelConfig>)
                            if (model.numerics.captureStageAudit)
                                audits.back().accepted = true;
                        break;
                    }
                    ++rejected;
                    const double half = h * 0.5;
                    if (!(half > 0 && half < h && t + half > t))
                        fail("integrator", t, "StepExhaustion: rejected microstep cannot shrink and advance");
                    h = half; // Nothing, including quadratures or counters, committed.
                }
                if (!accepted)
                    fail("integrator", t, candidate.negativeIncrement ? "StepExhaustion: NegativeQuadratureIncrement: 40 retries exhausted" : "StepExhaustion: 40 embedded-error/domain retries exhausted");
                if (stop)
                    candidate.state[V] = 0; // Explicit resolved event, zero-work support.
                checkState(candidate.state, t + h);
                if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
                    checkCompact(model, candidate.state, t + h);
                    const auto& old = *std::get<std::shared_ptr<const DynamicFuelAvailable>>(current_.fuel);
                    if (candidate.state[FUEL] > old.remainingFuelKg)
                        fail("dynamic_inventory", t + h, "InsufficientFuelStock");
                }
                stepWarnings |= candidate.warnings; // accepted segment only
                y = candidate.state;
                minimumStep = std::min(minimumStep, h);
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
        const RunStatus status = end == c.base.durationS ? RunStatus::Completed : (current_.motion.status == RunStatus::Running ? RunStatus::Running : RunStatus::Paused);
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
        double endpointContactForceN = 0;
        double lateralAcceleration = 0;
        const auto longitudinalEnd = evaluate(model, control, y, end, true, bridge);
        const std::array<double, 2> lateralAxles{longitudinalEnd.axles[0].normalForceN, longitudinalEnd.axles[1].normalForceN};
        checkAxleContact(lateralAxles, end, "lateral interval");
        if (mapped(c)) {
            aeroStep.intervalDefined = true;
            aeroStep.longitudinalHold = control.aeroHold;
            aeroStep.holdEndpoint = longitudinalEnd.mappedAero;
            aeroStep.warnings = stepWarnings | aeroStep.holdEndpoint.warnings;
        }
        if (lateralSpeed >= lateral::minimumSpeedMps) {
            auto params = lateralParameters(c);
            params.massKg = totalMass(c);
            const double sideForce = mapped(c) ? aeroStep.holdEndpoint.wrench.forceN[1] : 0.5 * density(c) * c.crossWindDragAreaM2 * c.crossWindMps * std::abs(c.crossWindMps);
            const double yawMoment = mapped(c) ? aeroStep.holdEndpoint.wrench.momentAtCgNm[2] : 0;
            const auto lateralTrial = lateral::advanceWithStages(params, lateralState_, lateralSpeed,
                                                                 c.steerAngleRad, publicH, {sideForce, yawMoment});
            const auto contactStage = [&](const lateral::State& stage, double time, const char* phase) {
                // Body +Y, contact patches, N: the instantaneous contact forces
                // alone produce roll moment h*(Fyf+Fyr). The CG side force is
                // already the RK4 input, and has no additional roll arm here.
                const double front = params.frontCorneringStiffnessNPerRad *
                                     (c.steerAngleRad - (stage.lateralVelocityMps + params.frontAxleToCgM * stage.yawRateRadS) / lateralSpeed);
                const double rear = params.rearCorneringStiffnessNPerRad *
                                    ((params.rearAxleToCgM * stage.yawRateRadS - stage.lateralVelocityMps) / lateralSpeed);
                checkWheelContact(wheelLoadsFromMoment(c, lateralAxles, c.cgHeightM * (front + rear)), time, phase);
                return front + rear;
            };
            constexpr std::array fractions{0., .5, .5, 1.};
            constexpr std::array phases{"RK4 k1", "RK4 k2", "RK4 k3", "RK4 k4"};
            for (std::size_t j = 0; j < lateralTrial.stages.size(); ++j)
                contactStage(lateralTrial.stages[j], begin + fractions[j] * publicH, phases[j]);
            endpointContactForceN = contactStage(lateralTrial.endpoint, end, "RK4 endpoint");
            // Body +Y acceleration, m/s2, from this RK4 endpoint's contact
            // forces plus its actual constant CG input, never a sampled wrench.
            lateralAcceleration = (endpointContactForceN + sideForce) / params.massKg;
            lateralNext = lateralTrial.endpoint;
            if (mapped(c)) {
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
        for (const double value : {lateralNext.lateralVelocityMps, lateralNext.yawRateRadS,
                                   headingNext, worldXNext, worldYNext, lateralAcceleration})
            if (!std::isfinite(value))
                fail("lateral", end, "non-finite candidate kinematics");
        // Publication re-evaluates the actual published vy/heading, not the hold.
        Control publication = control;
        if (mapped(c))
            publication.aeroHold = {lateralActive ? lateralNext.lateralVelocityMps : 0.0, headingNext};
        auto candidate = makeSnapshot(model, y, publication, end, status,
                                      current_.internalSubsteps + count, bridge);
        if (mapped(c)) {
            aeroStep.warnings |= candidate.mappedAero.warnings;
            candidate.mappedAeroStep = aeroStep;
        }
        candidate.lateralVelocityMps = lateralActive ? lateralNext.lateralVelocityMps : 0.0;
        candidate.yawRateRadS = lateralActive ? lateralNext.yawRateRadS : 0.0;
        candidate.lateralAccelerationMps2 = lateralAcceleration;
        candidate.headingRad = headingNext;
        candidate.lateralPositionM = worldYNext;
        if (modelGrade(model) != 0) {
            worldXNext = candidate.motion.worldXPositionM;
            candidate.lateralPositionM = worldYNext = 0;
        } else {
            candidate.motion.worldXPositionM = worldXNext;
        }
        candidate.worldXPositionM = worldXNext;
        candidate.steerAngleRad = c.steerAngleRad;
        // Quasi-static lateral load split at the accepted endpoint (diagnostic;
        // does not feed tire forces, so no algebraic loop). Wheel lift is an
        // explicit out-of-domain failure before any state is committed.
        const auto wheels = wheelLoadsFromMoment(
            c, {candidate.axles[0].normalForceN, candidate.axles[1].normalForceN},
            c.cgHeightM * endpointContactForceN);
        checkAxleContact({candidate.axles[0].normalForceN, candidate.axles[1].normalForceN}, end, "accepted publication");
        checkWheelContact(wheels, end, "accepted publication");
        for (std::size_t a = 0; a < 2; ++a) {
            candidate.axles[a].leftNormalForceN = wheels[a].leftN;
            candidate.axles[a].rightNormalForceN = wheels[a].rightN;
        }
        candidate.pathRadiusM = std::abs(candidate.yawRateRadS) > 1e-9 ? lateralSpeed / candidate.yawRateRadS : 0.0;
        if (!std::isfinite(candidate.pathRadiusM))
            fail("lateral", end, "non-finite path radius");
        if constexpr (std::is_same_v<C, DynamicFuelConfig>) {
            const auto& old = *std::get<std::shared_ptr<const DynamicFuelAvailable>>(current_.fuel);
            auto add = [&](double a, double delta) {
                const double sum = a + delta;
                if (!std::isfinite(sum) || (delta != 0 && sum == a))
                    fail("dynamic_commit", end, "NonFiniteOrLostAccumulatedIncrement");
                return sum;
            };
            const double stock = old.remainingFuelKg - y[FUEL];
            if (!std::isfinite(stock) || stock < 0 || (y[FUEL] != 0 && stock == old.remainingFuelKg))
                fail("dynamic_commit", end, "InsufficientStockOrLostInventoryDecrement");
            if (old.generation == std::numeric_limits<std::uint64_t>::max() ||
                rejected > std::numeric_limits<std::uint64_t>::max() - old.rejectedTrials ||
                evaluations > std::numeric_limits<std::uint64_t>::max() - old.stageEvaluations)
                fail("dynamic_commit", end, "GenerationOrCounterOverflow");
            auto fuel = std::make_shared<DynamicFuelAvailable>(DynamicFuelAvailable{
                dynamicPorts(model, *bridge, y, end), old.initialFuelKg, stock, add(old.consumedFuelKg, y[FUEL]),
                add(old.accessoryEnergyJ, y[ACCESSORY]), add(old.transmissionLossJ, y[TRANSMISSIONLOSS]),
                add(old.shaftWorkJ, y[SHAFTWORK]), add(old.engineWorkJ, y[ENGINEWORK]), add(old.rearNetWorkJ, y[REARNETWORK]),
                begin, end, old.generation + 1, old.rejectedTrials + rejected, old.stageEvaluations + evaluations,
                old.minimumInternalStepS == 0 ? minimumStep : std::min(old.minimumInternalStepS, minimumStep),
                DynamicCoverage::CompleteStageQuadrature, bound_, dynamic_, std::move(audits)});
            candidate.fuel = std::shared_ptr<const DynamicFuelAvailable>(std::move(fuel));
        }
        // Atomic logical commit of complete state + energy + discrete events.
        current_ = std::move(candidate);
        lateralState_ = lateralNext;
        headingRad_ = headingNext;
        worldXPositionM_ = worldXNext;
        lateralPositionM_ = worldYNext;
        shiftRemainingS_ = remaining;
        gearDwellS_ = dwell;
        ++acceptedSteps_;
    } catch (...) {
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
