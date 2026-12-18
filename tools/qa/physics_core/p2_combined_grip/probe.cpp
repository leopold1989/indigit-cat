// PHYS-CORE-1218-P2 probe. Calls the unmodified extended, wheel-contact and
// planar solvers. Analytic lateral motion, friction budgets and the Z-fixture
// closed form are local reconstructions. They are not a measured ice tire.
#include "vehicle/common/sha256.hpp"
#include "vehicle/component_dynamics.hpp"
#include "vehicle/extended.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace {
namespace c = vehicle::component;
namespace wc = vehicle::wheel_contact;
namespace cd = vehicle::component_dynamics;

constexpr double kGravity = 9.80665; // standard gravity used by src/extended.cpp
constexpr double kInitialSpeed = 20.0;
constexpr double kDuration = 2.0;
constexpr double kStep = 0.001;
constexpr double kSteer = 0.03;
constexpr double kBrake = 0.15; // assumed command in (0,1], not a measured pedal
constexpr double kSampleSpeed = 10.0;
constexpr double kSampleKappa = 0.02;
constexpr double kSampleAlpha = 0.02;
constexpr double kContactRadius = 0.32;
constexpr double kPlanarBrake = 10.0;
constexpr double kLateralFloor = vehicle::lateral::minimumSpeedMps;

struct Bicycle {
    double mass = 0, inertia = 0, a = 0, b = 0, cf = 0, cr = 0;
};
struct LatState {
    double vy = 0, r = 0;
};
struct LatForce {
    double front = 0, rear = 0, ay = 0;
};

LatForce lateralForce(const Bicycle& p, double speed, double steer, const LatState& s) {
    const double frontSlip = steer - (s.vy + p.a * s.r) / speed;
    const double rearSlip = (p.b * s.r - s.vy) / speed;
    LatForce f;
    f.front = p.cf * frontSlip;
    f.rear = p.cr * rearSlip;
    f.ay = (f.front + f.rear) / p.mass;
    return f;
}

LatState rk4(const Bicycle& p, const LatState& s, double speed, double steer, double h) {
    const auto rate = [&](const LatState& z) {
        const auto f = lateralForce(p, speed, steer, z);
        LatState d;
        d.vy = f.ay - speed * z.r;
        d.r = (p.a * f.front - p.b * f.rear) / p.inertia;
        return d;
    };
    const auto add = [](LatState a, const LatState& b, double scale) {
        a.vy += scale * b.vy;
        a.r += scale * b.r;
        return a;
    };
    const LatState k1 = rate(s);
    const LatState k2 = rate(add(s, k1, 0.5 * h));
    const LatState k3 = rate(add(s, k2, 0.5 * h));
    const LatState k4 = rate(add(s, k3, h));
    return add(add(add(add(s, k1, h / 6.0), k2, h / 3.0), k3, h / 3.0), k4, h / 6.0);
}

struct Steady {
    bool defined = false;
    double understeer = 0, denominator = 0, yaw = 0, ay = 0;
};

Steady steady(const Bicycle& p, double speed, double steer) {
    Steady s;
    const double wheelbase = p.a + p.b;
    s.understeer = (p.mass / wheelbase) * (p.b / p.cf - p.a / p.cr);
    s.denominator = wheelbase + s.understeer * speed * speed;
    if (!(speed >= kLateralFloor) || steer == 0.0 || s.denominator == 0.0 || !std::isfinite(s.denominator))
        return s;
    s.defined = true;
    s.yaw = speed * steer / s.denominator;
    s.ay = speed * s.yaw;
    return s;
}

double roadFactor(vehicle::RoadCondition road) {
    switch (road) {
    case vehicle::RoadCondition::Dry:
        return 1.0;
    case vehicle::RoadCondition::Wet:
        return 0.65;
    case vehicle::RoadCondition::Snow:
        return 0.30;
    case vehicle::RoadCondition::Ice:
        return 0.12;
    }
    throw std::logic_error("unknown road");
}

const char* roadName(vehicle::RoadCondition road) {
    switch (road) {
    case vehicle::RoadCondition::Dry:
        return "Dry";
    case vehicle::RoadCondition::Wet:
        return "Wet";
    case vehicle::RoadCondition::Snow:
        return "Snow";
    case vehicle::RoadCondition::Ice:
        return "Ice";
    }
    return "unknown";
}

double temperatureGrip(double temperatureK, double optimalK) {
    const double offset = (temperatureK - optimalK) / 45.0;
    return 0.45 + 0.55 * std::exp(-offset * offset);
}

const char* statusName(vehicle::RunStatus status) {
    switch (status) {
    case vehicle::RunStatus::Ready:
        return "Ready";
    case vehicle::RunStatus::Running:
        return "Running";
    case vehicle::RunStatus::Paused:
        return "Paused";
    case vehicle::RunStatus::Completed:
        return "Completed";
    case vehicle::RunStatus::Failed:
        return "Failed";
    }
    return "unknown";
}

std::string cell(std::string text) {
    for (char& c : text)
        if (c == ',' || c == '\n' || c == '\r' || c == '"')
            c = ';';
    return text;
}

template <class... Ts>
void csv(std::ostream& out, const Ts&... fields) {
    bool first = true;
    auto write = [&](const auto& field) {
        if (!first)
            out << ',';
        first = false;
        out << field;
    };
    (write(fields), ...);
    out << '\n';
}

int signOf(double value) {
    if (value > 0)
        return 1;
    if (value < 0)
        return -1;
    return 0;
}

const char* screenOf(double demand, double budget) {
    if (!(std::isfinite(demand) && std::isfinite(budget)))
        return "undefined";
    return std::abs(demand) <= budget ? "inside" : "outside";
}

struct CaseSpec {
    const char* id;
    vehicle::RoadCondition road;
    double steer;
    double brake;
};

struct Point {
    double time = 0, speed = 0, ay = 0, yaw = 0, ax = 0, vy = 0;
    double ayIndependent = 0, yawIndependent = 0, vyIndependent = 0, kinematicAy = 0;
};

struct CaseRun {
    CaseSpec spec{};
    bool constructed = false;
    std::string stopReason;
    vehicle::ExtendedSnapshot initial{}, final_{};
    std::size_t steps = 0;
    double maxAyError = 0, maxYawError = 0, maxVyError = 0;
    std::vector<Point> samples;
    Bicycle bicycle{};
    Steady steadyAtInitial{};
};

vehicle::ExtendedConfig demo(const CaseSpec& spec) {
    auto config = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    config.road = spec.road;
    config.steerAngleRad = spec.steer;
    config.base.initialSpeedMps = kInitialSpeed;
    config.base.durationS = kDuration;
    config.base.stepS = kStep;
    config.base.throttle = 0;
    config.base.brake = spec.brake;
    config.base.roadGrade = 0;
    config.base.windMps = 0;
    config.base.rollingCoefficient = 0;
    config.base.dragAreaM2 = 0;
    config.roofDragAreaM2 = 0;
    return config;
}

Bicycle bicycleFrom(const vehicle::ExtendedConfig& config) {
    const auto& lateral = config.lateralAssumed;
    return {config.base.massKg + config.payloadKg, lateral.yawInertiaKgM2, lateral.frontAxleToCgM,
            lateral.rearAxleToCgM, lateral.frontCorneringStiffnessNPerRad, lateral.rearCorneringStiffnessNPerRad};
}

Point observe(const vehicle::ExtendedSnapshot& snap, const LatState& state, const LatForce& force, bool lateralPublished) {
    Point p;
    p.time = snap.motion.timeS;
    p.speed = snap.motion.speedMps;
    p.ay = snap.lateralAccelerationMps2;
    p.yaw = snap.yawRateRadS;
    p.ax = snap.motion.accelerationMps2;
    p.vy = snap.lateralVelocityMps;
    p.kinematicAy = p.speed * p.yaw;
    if (lateralPublished) {
        p.ayIndependent = force.ay;
        p.yawIndependent = state.r;
        p.vyIndependent = state.vy;
    }
    return p;
}

CaseRun runCase(const CaseSpec& spec) {
    CaseRun run;
    run.spec = spec;
    const auto config = demo(spec);
    run.bicycle = bicycleFrom(config);
    run.steadyAtInitial = steady(run.bicycle, kInitialSpeed, spec.steer);
    vehicle::ExtendedExperiment experiment(config);
    run.constructed = true;
    run.initial = experiment.snapshot();
    LatState state;
    LatForce force;
    bool published = false;
    run.samples.push_back(observe(run.initial, state, force, false));
    experiment.start();
    double previousTime = run.initial.motion.timeS;
    double nextMark = 0.1;
    auto snap = run.initial;
    for (int guard = 0; guard < 100000; ++guard) {
        snap = experiment.snapshot();
        if (snap.motion.status != vehicle::RunStatus::Running && snap.motion.status != vehicle::RunStatus::Ready)
            break;
        try {
            experiment.step();
        } catch (const std::exception& error) {
            run.stopReason = error.what();
            snap = experiment.snapshot();
            break;
        }
        snap = experiment.snapshot();
        ++run.steps;
        const double h = snap.motion.timeS - previousTime;
        previousTime = snap.motion.timeS;
        published = snap.motion.speedMps >= kLateralFloor && h > 0;
        if (published) {
            state = rk4(run.bicycle, state, snap.motion.speedMps, spec.steer, h);
            force = lateralForce(run.bicycle, snap.motion.speedMps, spec.steer, state);
        } else {
            force = {};
        }
        const Point point = observe(snap, state, force, published);
        run.maxAyError = std::max(run.maxAyError, std::abs(point.ay - point.ayIndependent));
        run.maxYawError = std::max(run.maxYawError, std::abs(point.yaw - point.yawIndependent));
        run.maxVyError = std::max(run.maxVyError, std::abs(point.vy - point.vyIndependent));
        if (point.time + 1e-12 >= nextMark) {
            run.samples.push_back(point);
            nextMark = std::floor((point.time + 1e-9) / 0.1) * 0.1 + 0.1;
        }
        if (snap.motion.status != vehicle::RunStatus::Running)
            break;
    }
    run.final_ = experiment.snapshot();
    if (run.samples.empty() || run.samples.back().time != run.final_.motion.timeS)
        run.samples.push_back(observe(run.final_, state, force, published));
    return run;
}

void writeState(std::ostream& out, const CaseRun& run, const char* phase, const vehicle::ExtendedSnapshot& snap) {
    const auto& spec = run.spec;
    const auto config = demo(spec);
    const double muFront = config.base.frictionCoefficient * roadFactor(spec.road) *
                           temperatureGrip(snap.axles[0].tireTemperatureK, config.tireGripOptimalTemperatureK);
    const double muRear = config.base.frictionCoefficient * roadFactor(spec.road) *
                          temperatureGrip(snap.axles[1].tireTemperatureK, config.tireGripOptimalTemperatureK);
    const bool finalPhase = std::string(phase) == "final";
    const Point& sample = finalPhase ? run.samples.back() : run.samples.front();
    csv(out, spec.id, roadName(spec.road), spec.steer, spec.brake, phase, statusName(snap.motion.status), snap.motion.timeS,
        finalPhase ? run.steps : 0, snap.internalSubsteps, cell(finalPhase ? run.stopReason : ""), snap.motion.speedMps,
        snap.motion.accelerationMps2, snap.lateralAccelerationMps2, snap.yawRateRadS, snap.lateralVelocityMps, sample.ayIndependent,
        sample.yawIndependent, sample.vyIndependent, sample.kinematicAy, snap.axles[0].normalForceN, snap.axles[1].normalForceN,
        snap.axles[0].longitudinalForceN, snap.axles[1].longitudinalForceN, snap.axles[0].effectiveFriction,
        snap.axles[1].effectiveFriction, muFront, muRear, snap.axles[0].leftNormalForceN, snap.axles[0].rightNormalForceN,
        snap.axles[1].leftNormalForceN, snap.axles[1].rightNormalForceN, snap.axles[0].wheelSpeedRadS, snap.axles[1].wheelSpeedRadS,
        snap.axles[0].slipRatio, snap.axles[1].slipRatio, snap.axles[0].slipPowerW, snap.axles[1].slipPowerW,
        snap.axles[0].slipPowerW - snap.axles[0].slipVelocityMps * snap.axles[0].longitudinalForceN,
        snap.axles[1].slipPowerW - snap.axles[1].slipVelocityMps * snap.axles[1].longitudinalForceN, snap.axles[0].brakeTorqueNm,
        snap.axles[1].brakeTorqueNm, snap.steerAngleRad);
}

void writeScreen(std::ostream& out, const CaseRun& run, const char* phase, const vehicle::ExtendedSnapshot& snap, double ayIndependent) {
    const auto config = demo(run.spec);
    const double mass = run.bicycle.mass;
    const double muFront = config.base.frictionCoefficient * roadFactor(run.spec.road) *
                           temperatureGrip(snap.axles[0].tireTemperatureK, config.tireGripOptimalTemperatureK);
    const double muRear = config.base.frictionCoefficient * roadFactor(run.spec.road) *
                          temperatureGrip(snap.axles[1].tireTemperatureK, config.tireGripOptimalTemperatureK);
    const double staticNormal = mass * kGravity;
    const double staticFront = staticNormal * config.frontStaticLoadFraction;
    const double staticRear = staticNormal * (1.0 - config.frontStaticLoadFraction);
    const double budgetState = muFront * snap.axles[0].normalForceN + muRear * snap.axles[1].normalForceN;
    const double budgetStatic = muFront * staticFront + muRear * staticRear;
    double circle = 0;
    bool longitudinalSaturated = false;
    for (std::size_t axle = 0; axle < 2; ++axle) {
        const double mu = axle == 0 ? muFront : muRear;
        const double cap = mu * snap.axles[axle].normalForceN;
        const double fx = snap.axles[axle].longitudinalForceN;
        const double slack = cap * cap - fx * fx;
        if (slack < 0)
            longitudinalSaturated = true;
        else
            circle += std::sqrt(slack);
    }
    const auto atSpeed = steady(run.bicycle, snap.motion.speedMps, run.spec.steer);
    const double demand = mass * snap.lateralAccelerationMps2;
    const double demandIndependent = mass * ayIndependent;
    const double demandSteady = atSpeed.defined ? mass * atSpeed.ay : 0;
    const double steadyBudgetMargin = atSpeed.defined ? std::abs(demandSteady) - budgetStatic : NAN;
    csv(out, run.spec.id, phase, mass, snap.lateralAccelerationMps2, ayIndependent, atSpeed.defined ? atSpeed.ay : 0,
        snap.motion.speedMps * snap.yawRateRadS, demand, demandIndependent, atSpeed.defined ? demandSteady : 0, muFront, muRear,
        snap.axles[0].normalForceN, snap.axles[1].normalForceN, staticFront, staticRear, budgetState, budgetStatic,
        snap.axles[0].longitudinalForceN, snap.axles[1].longitudinalForceN, circle, std::abs(demand) - budgetState, steadyBudgetMargin,
        screenOf(demand, budgetState), atSpeed.defined ? screenOf(demandSteady, budgetStatic) : "undefined", screenOf(demand, circle),
        longitudinalSaturated ? "longitudinal_axle_exceeds_mu_fz" : "longitudinal_inside_axle_cap",
        muFront - snap.axles[0].effectiveFriction, muRear - snap.axles[1].effectiveFriction, atSpeed.understeer, atSpeed.denominator);
}

const std::pair<const char*, double> kZ[]{{"PCX1", 1}, {"PDX1", 1}, {"PDX2", 0}, {"PDX3", 0}, {"PEX1", 0}, {"PEX2", 0}, {"PEX3", 0}, {"PEX4", 0}, {"PKX1", 1}, {"PKX2", 0}, {"PKX3", 0}, {"PHX1", 0}, {"PHX2", 0}, {"PVX1", 0}, {"PVX2", 0}, {"RBX1", 1}, {"RBX2", 0}, {"RBX3", 0}, {"RCX1", 1}, {"REX1", 0}, {"REX2", 0}, {"RHX1", 0}, {"PTX1", 0}, {"PTX2", 0}, {"PTX3", 0}, {"PCY1", 1}, {"PDY1", 1}, {"PDY2", 0}, {"PDY3", 0}, {"PEY1", 0}, {"PEY2", 0}, {"PEY3", 0}, {"PEY4", 0}, {"PKY1", -1}, {"PKY2", 1}, {"PKY3", 0}, {"PHY1", 0}, {"PHY2", 0}, {"PHY3", 0}, {"PVY1", 0}, {"PVY2", 0}, {"PVY3", 0}, {"PVY4", 0}, {"RBY1", 1}, {"RBY2", 0}, {"RBY3", 0}, {"RCY1", 1}, {"REY1", 0}, {"REY2", 0}, {"RHY1", 0}, {"RHY2", 0}, {"RVY1", 0}, {"RVY2", 0}, {"RVY3", 0}, {"RVY4", 0}, {"RVY5", 0}, {"RVY6", 0}, {"PTY1", 0}, {"PTY2", 0}, {"PEY5", 0}, {"PKY4", 2}, {"PKY5", 0}, {"PKY6", 0}, {"PKY7", 0}, {"PPY1", 0}, {"PPY2", 0}, {"PPY3", 0}, {"PPY4", 0}, {"PPY5", 0}, {"RBY4", 0}, {"LFZO", 1}, {"LCX", 1}, {"LMUX", 1}, {"LEX", 1}, {"LKX", 1}, {"LHX", 1}, {"LVX", 1}, {"LGAX", 1}, {"LCY", 1}, {"LMUY", 1}, {"LEY", 1}, {"LKY", 1}, {"LKYG", 1}, {"LHY", 1}, {"LVY", 1}, {"LGAY", 1}, {"LTR", 1}, {"LRES", 1}, {"LGAZ", 1}, {"LXAL", 1}, {"LYKA", 1}, {"LVYKA", 1}, {"LS", 1}, {"LSGKP", 1}, {"LSGAL", 1}, {"LGYR", 1}, {"LMX", 1}, {"LVMX", 1}, {"LMY", 1}, {"FNOMIN", 1000}};
static_assert(sizeof(kZ) / sizeof(kZ[0]) == 100, "DES032-Z fixture binds 100 coefficients");

std::string zBytes(const char* assumption) {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << assumption << '\n' << std::setprecision(17);
    for (const auto& [name, value] : kZ)
        out << name << '=' << value << '\n';
    return out.str();
}

bool zReductionApplies() {
    const auto value = [](const char* name) {
        for (const auto& field : kZ)
            if (std::string(field.first) == name)
                return field.second;
        return std::numeric_limits<double>::quiet_NaN();
    };
    const char* unit[]{"LCX", "LMUX", "LEX", "LKX", "LHX", "LVX", "LCY", "LMUY", "LEY", "LKY", "LHY", "LVY", "LXAL", "LYKA", "LVYKA", "LFZO"};
    for (const char* name : unit)
        if (value(name) != 1)
            return false;
    return value("PCX1") == 1 && value("PDX1") == 1 && value("PDX2") == 0 && value("PKX1") == 1 && value("PKX2") == 0 &&
           value("PKX3") == 0 && value("PHX1") == 0 && value("PHX2") == 0 && value("PVX1") == 0 && value("PVX2") == 0 &&
           value("PEX1") == 0 && value("PEX2") == 0 && value("PEX3") == 0 && value("PEX4") == 0 && value("RBX1") == 1 &&
           value("RBX2") == 0 && value("RBX3") == 0 && value("RCX1") == 1 && value("REX1") == 0 && value("REX2") == 0 &&
           value("RHX1") == 0 && value("PCY1") == 1 && value("PDY1") == 1 && value("PDY2") == 0 && value("PDY3") == 0 &&
           value("PKY1") == -1 && value("PKY2") == 1 && value("PKY3") == 0 && value("PKY4") == 2 && value("PKY5") == 0 &&
           value("PKY6") == 0 && value("PKY7") == 0 && value("RBY1") == 1 && value("RBY2") == 0 && value("RBY3") == 0 &&
           value("RBY4") == 0 && value("RCY1") == 1 && value("REY1") == 0 && value("REY2") == 0 && value("RHY1") == 0 &&
           value("RHY2") == 0 && value("RVY1") == 0 && value("RVY2") == 0 && value("RVY3") == 0 && value("RVY4") == 0 &&
           value("RVY5") == 0 && value("RVY6") == 0 && value("FNOMIN") == 1000;
}

struct ClosedForce {
    bool defined = false;
    double fx = 0, fy = 0;
};

ClosedForce zClosed(double fz, double kappa, double alpha) {
    ClosedForce f;
    if (!zReductionApplies() || fz != 1000.0)
        return f;
    const double divisor = std::sqrt((1.0 + kappa * kappa) * (1.0 + alpha * alpha));
    f.defined = true;
    f.fx = 1000.0 * kappa / divisor;
    f.fy = 1000.0 * alpha / divisor;
    return f;
}

double extendedAxleForce(double mu, double fz, double stiffness, double kappa) {
    const double limit = mu * fz;
    return limit * std::tanh(stiffness * kappa / limit);
}

c::SourceRecord assumedSource(const std::string& identity, const std::string& unit, const std::string& bytes,
                              const std::string& reference, const std::string& version, const std::string& domain,
                              const std::string& frame, const std::string& point, std::size_t count, const std::string& constraint,
                              double range) {
    c::SourceRecord s;
    s.source = c::Source::Assumed;
    s.sourceReference = reference;
    s.sourceHash = vehicle::common::sha256(bytes);
    s.applicableIdentity = identity;
    s.sourceVersion = version;
    s.originalUnits = unit;
    s.siUnits = unit;
    s.conversionReference = "explicit SI";
    s.frame = frame;
    s.referencePoint = point;
    s.quantityDefinition = "explicit mathematical definition";
    s.extractionDate = "2026-10-23";
    s.licenseStatus = "original assumption";
    s.uncertainty = "缺失";
    s.domainReference = domain;
    s.fixedConstraint = constraint;
    s.valueRangeSI.assign(count, c::Range{-range, range});
    return s;
}

c::ComponentVehicle contactVehicle() {
    constexpr auto geometry = "DES031 A SI: a1.2 b1.6 tf1.6 tr1.5 h.55 ms1400 mu50x4 loaded.30 eff.32 offsets0 Is500/1800/2000 Iu1/2/1 spin2";
    c::VehicleDefinition d;
    d.identity = "DES032-independent-math";
    d.configurationId = "A";
    d.loadingId = "fixed-A";
    d.definitionSchema = std::string(c::definitionSchema);
    d.geometryContract = std::string(c::geometryContract);
    d.massContract = std::string(c::massContract);
    d.domain = c::ParameterDomain{"A", "1", d.identity, d.loadingId, c::SourcePolicy::Exploratory, "math only", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero reference angles", "no runtime suspension", true, {}};
    const auto gp = [&](const std::string& path, auto value, const std::string& unit, const std::string& point = "quantity_definition") {
        std::size_t count = 1;
        if constexpr (!std::is_same_v<std::decay_t<decltype(value)>, double>)
            count = value.size();
        auto s = assumedSource(d.identity, unit, geometry, "inline:DES032-math", "math-1", "A/1", "B", point, count, "", 1e8);
        d.domain->ranges[path] = s.valueRangeSI;
        return c::Parameter<decltype(value)>{value, s};
    };
    d.geometry.aM = gp("geometry.aM", 1.2, "m");
    d.geometry.bM = gp("geometry.bM", 1.6, "m");
    d.geometry.frontTrackM = gp("geometry.frontTrackM", 1.6, "m");
    d.geometry.rearTrackM = gp("geometry.rearTrackM", 1.5, "m");
    d.geometry.totalCgHeightM = gp("geometry.totalCgHeightM", 0.55, "m");
    d.mass.sprungKg = gp("mass.sprungKg", 1400.0, "kg");
    d.mass.sprungInertiaAtCgKgM2 = gp("mass.sprungInertiaAtCgKgM2", c::Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = d.wheels[i];
        const std::string p = "wheels[" + std::to_string(i) + "].";
        w.unsprungKg = gp(p + "unsprungKg", 50.0, "kg");
        w.loadedRadiusM = gp(p + "loadedRadiusM", 0.30, "m");
        w.effectiveRadiusM = gp(p + "effectiveRadiusM", kContactRadius, "m");
        w.unsprungCgFromCenterM = gp(p + "unsprungCgFromCenterM", c::Vector3{0, 0, 0}, "m", "W_" + std::to_string(i));
        w.lockedInertiaAtUnsprungCgKgM2 = gp(p + "lockedInertiaAtUnsprungCgKgM2", c::Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "U0_" + std::to_string(i));
        w.spinInertiaKgM2 = gp(p + "spinInertiaKgM2", 2.0, "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return c::ComponentVehicle(d);
}

wc::ContactDefinition contactDefinition() {
    constexpr auto assumption = "DES032 Z complete100 coefficients explicitly named by zFields below; assumed mathematics only";
    const std::string bytes = zBytes(assumption);
    wc::ContactDefinition d;
    d.schema = std::string(wc::configSchema);
    d.configurationId = "contact-Z";
    d.component = contactVehicle();
    d.lowSpeedContract = std::string(wc::lowSpeedContract);
    d.kinematicsContract = std::string(wc::kinematicsContract);
    d.radiusWrenchContract = std::string(wc::radiusWrenchContract);
    const std::string& identity = d.component->definition().identity;
    d.vEpsilonMps = {0.5, assumedSource(identity, "m/s", bytes, "inline:DES032-math", "math-1", "contact-contract/1", "C", "contact_reference_line", 1, "", 1e8)};
    d.kinematicsSource = assumedSource(identity, "1", bytes, "inline:DES032-math", "math-1", "contact-contract/1", "B", "quantity_definition", 1, "", 1e8);
    d.radiusClosureSource = d.kinematicsSource;
    for (std::size_t i = 0; i < 4; ++i) {
        wc::TireDefinition t;
        t.wheelId = static_cast<c::WheelId>(i);
        t.identity = "DES032-Z";
        t.model = vehicle::tire::TireModel{};
        t.model->provenance = "assumed";
        t.model->sourceFrame = std::string(wc::canonicalSide);
        t.model->sourceSchema = std::string(wc::coefficientConvention);
        t.canonicalSide = std::string(wc::canonicalSide);
        t.coefficientConvention = std::string(wc::coefficientConvention);
        t.installationWheelIds = {c::WheelId::FL, c::WheelId::FR, c::WheelId::RL, c::WheelId::RR};
        for (const auto& [name, value] : kZ)
            wc::bindCoefficient(t, name, value);
        t.source = assumedSource(t.identity, std::string(wc::coefficientConvention), bytes, "inline:DES032-math", "math-1", "Z-domain/1", "C", "P", 100, "", 1e8);
        t.domain = wc::ContactDomain{"Z-domain", "1", t.identity, "inline DES032 domain", "assumed math", c::Range{100, 10000}, c::Range{0, 60}, c::Range{-10, 10}, c::Range{-200, 200}, c::Range{-2, 2}, c::Range{-0.6, 0.6}, c::Range{-0.3, 0.3}, c::Range{280, 350}, c::Range{180000, 300000}, c::Range{0.1, 0.6}, c::Range{0.1, 0.6}};
        d.wheels[i] = t;
    }
    return d;
}

cd::PlanarDefinition planarDefinition(double brake) {
    constexpr auto assumption = "DES034 P assumed SI: a=b1.4 tracks1.6 h.55 ms1400 mu50x4 Is500/1800/2000 Iu3I J2 dU0 loaded.30 Reff.32 g2.5 N1000 steer0 T300 p240000; complete named Z coefficients below; independent mathematical identity";
    const std::string bytes = zBytes(assumption);
    const std::string identity = "DES034-P-planar-assumed-1";
    const std::string constraint = "ideal planar locks; balanced rotor; fixed steer; explicit domains";
    const auto source = [&](const std::string& unit, const std::string& domain = "planar-1", const std::string& frame = "B",
                            const std::string& point = "quantity_definition", std::size_t count = 1, double range = 1e100) {
        return assumedSource(identity, unit, bytes, "inline:DES034-P", "P-1", domain, frame, point, count, constraint, range);
    };
    c::VehicleDefinition vehicle;
    vehicle.identity = identity;
    vehicle.configurationId = "P";
    vehicle.loadingId = "P-fixed";
    vehicle.definitionSchema = c::definitionSchema;
    vehicle.geometryContract = c::geometryContract;
    vehicle.massContract = c::massContract;
    vehicle.domain = c::ParameterDomain{"geometry-P", "1", identity, vehicle.loadingId, c::SourcePolicy::Exploratory, "mathematical only", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero reference angles", "no free suspension", true, {}};
    const auto gp = [&](const std::string& path, auto value, const std::string& unit, const std::string& point = "quantity_definition") {
        std::size_t count = 1;
        if constexpr (!std::is_same_v<std::decay_t<decltype(value)>, double>)
            count = value.size();
        auto s = assumedSource(identity, unit, bytes, "inline:DES034-P", "P-1", "geometry-P/1", "B", point, count, constraint, 1e100);
        vehicle.domain->ranges[path] = s.valueRangeSI;
        return c::Parameter<decltype(value)>{value, s};
    };
    vehicle.geometry.aM = gp("geometry.aM", 1.4, "m");
    vehicle.geometry.bM = gp("geometry.bM", 1.4, "m");
    vehicle.geometry.frontTrackM = gp("geometry.frontTrackM", 1.6, "m");
    vehicle.geometry.rearTrackM = gp("geometry.rearTrackM", 1.6, "m");
    vehicle.geometry.totalCgHeightM = gp("geometry.totalCgHeightM", 0.55, "m");
    vehicle.mass.sprungKg = gp("mass.sprungKg", 1400.0, "kg");
    vehicle.mass.sprungInertiaAtCgKgM2 = gp("mass.sprungInertiaAtCgKgM2", c::Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        const std::string p = "wheels[" + std::to_string(i) + "].";
        auto& w = vehicle.wheels[i];
        w.unsprungKg = gp(p + "unsprungKg", 50.0, "kg");
        w.loadedRadiusM = gp(p + "loadedRadiusM", 0.30, "m");
        w.effectiveRadiusM = gp(p + "effectiveRadiusM", kContactRadius, "m");
        w.unsprungCgFromCenterM = gp(p + "unsprungCgFromCenterM", c::Vector3{0, 0, 0}, "m", "W_" + std::to_string(i));
        w.lockedInertiaAtUnsprungCgKgM2 = gp(p + "lockedInertiaAtUnsprungCgKgM2", c::Tensor3{3, 0, 0, 0, 3, 0, 0, 0, 3}, "kg*m^2", "U0_" + std::to_string(i));
        w.spinInertiaKgM2 = gp(p + "spinInertiaKgM2", 2.0, "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    wc::ContactDefinition contact;
    contact.schema = wc::configSchema;
    contact.configurationId = "P-Z";
    contact.component = c::ComponentVehicle(vehicle);
    contact.lowSpeedContract = wc::lowSpeedContract;
    contact.kinematicsContract = wc::kinematicsContract;
    contact.radiusWrenchContract = wc::radiusWrenchContract;
    contact.vEpsilonMps = {0.5, source("m/s", "contact-contract/1", "C", "contact_reference_line")};
    contact.kinematicsSource = source("1", "contact-contract/1");
    contact.radiusClosureSource = contact.kinematicsSource;
    for (std::size_t i = 0; i < 4; ++i) {
        wc::TireDefinition t;
        t.wheelId = static_cast<c::WheelId>(i);
        t.identity = "DES032-Z";
        t.model = vehicle::tire::TireModel{};
        t.model->provenance = "assumed";
        t.model->sourceFrame = wc::canonicalSide;
        t.model->sourceSchema = wc::coefficientConvention;
        t.canonicalSide = wc::canonicalSide;
        t.coefficientConvention = wc::coefficientConvention;
        t.installationWheelIds = {c::WheelId::FL, c::WheelId::FR, c::WheelId::RL, c::WheelId::RR};
        for (const auto& [name, value] : kZ)
            wc::bindCoefficient(t, name, value);
        t.source = assumedSource(t.identity, std::string(wc::coefficientConvention), bytes, "inline:DES034-P", "P-1", "Z/1", "C", "P", 100, constraint, 1e100);
        t.domain = wc::ContactDomain{"Z", "1", t.identity, "DES032 Z explicit domain", "assumed", c::Range{100, 10000}, c::Range{0, 60}, c::Range{-10, 10}, c::Range{-200, 200}, c::Range{-2, 2}, c::Range{-0.6, 0.6}, c::Range{-0.3, 0.3}, c::Range{280, 350}, c::Range{180000, 300000}, c::Range{0.1, 0.6}, c::Range{0.1, 0.6}};
        contact.wheels[i] = t;
    }
    cd::PlanarDefinition d;
    d.schema = cd::configSchema;
    d.configurationId = "P-planar";
    d.contact = contact;
    d.reductionContract = cd::reductionContract;
    d.reductionSource = source("1");
    d.gravityMps2 = {2.5, source("m/s^2", "planar-1", "W")};
    d.otherMechanicalLosses = cd::otherMechanicalLosses;
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = d.wheels[i];
        w.wheelId = static_cast<c::WheelId>(i);
        w.steerRad = {0.0, source("rad")};
        w.normalLoadN = {1000.0, source("N")};
        w.temperatureK = {300.0, source("K")};
        w.pressurePa = {240000.0, source("Pa")};
        w.roadVelocityWorldMps = {c::Vector3{0, 0, 0}, source("m/s", "planar-1", "W", "quantity_definition", 3)};
    }
    cd::PlanarDomain domain;
    domain.version = "planar-1";
    domain.source = source(std::string(cd::domainUnits), "planar-1", "B/W", "quantity_definition", 14);
    domain.timeS = c::Range{0, 10};
    domain.vxBodyMps = c::Range{0, 60};
    domain.vyBodyMps = c::Range{-10, 10};
    domain.yawRateRadS = c::Range{-1.5, 1.5};
    domain.spinRelativeRadS = c::Range{-200, 200};
    domain.steerRad = c::Range{-0.15, 0.15};
    domain.XWorldM = c::Range{-1000, 1000};
    domain.YWorldM = c::Range{-1000, 1000};
    domain.yawUnwrappedRad = c::Range{-10000, 10000};
    domain.wheelAngleRelativeRad = c::Range{-10000, 10000};
    domain.driveTorqueNm = c::Range{-1000, 1000};
    domain.brakeMagnitudeNm = c::Range{0, 1000};
    domain.aeroForceComponentN = c::Range{-10000, 10000};
    domain.aeroMomentComponentNm = c::Range{-10000, 10000};
    d.domain = domain;
    cd::DP54Settings settings;
    settings.integratorContract = cd::integratorContract;
    settings.source = source(std::string(cd::solverUnits), "planar-1", "B/W", "quantity_definition", 13);
    settings.relativeTolerance = 1e-7;
    settings.positionAbsoluteToleranceM = 1e-9;
    settings.angleAbsoluteToleranceRad = 1e-10;
    settings.linearVelocityAbsoluteToleranceMps = 1e-8;
    settings.angularVelocityAbsoluteToleranceRadS = 1e-8;
    settings.workAbsoluteToleranceJ = 1e-7;
    settings.initialInternalStepS = 0.001;
    settings.maxInternalStepS = 0.001;
    settings.safetyFactor = 0.9;
    settings.minimumFactor = 0.1;
    settings.maximumFactor = 2;
    settings.maxTrials = 4096;
    settings.maxConsecutiveRejected = 20;
    d.solver = settings;
    cd::LoadProgram program;
    program.version = cd::loadProgramContract;
    program.source = source("1");
    program.quantitySources["timeS"] = source("s", "planar-1", "W");
    for (const char* name : {"FL", "FR", "RL", "RR"}) {
        program.quantitySources[std::string("driveTorqueNm.") + name] = source("N*m");
        program.quantitySources[std::string("brakeMagnitudeNm.") + name] = source("N*m");
    }
    program.quantitySources["aero.pointB"] = source("m", "planar-1", "B", "G0-planar-total", 3);
    program.quantitySources["aero.forceB"] = source("N", "planar-1", "B", "G0-planar-total", 3);
    program.quantitySources["aero.momentAtPointBNm"] = source("N*m", "planar-1", "B", "G0-planar-total", 3);
    for (double time : {0.0, 10.0}) {
        cd::LoadKnot knot;
        knot.timeS = time;
        for (std::size_t i = 0; i < 4; ++i) {
            knot.driveTorqueNm[i] = 0;
            knot.brakeMagnitudeNm[i] = brake;
        }
        knot.aero = cd::AeroAtReference{cd::AeroMode::Disabled, "G0-planar-total", c::Vector3{0, 0, 0.55}, c::Vector3{0, 0, 0}, c::Vector3{0, 0, 0}};
        program.knots.push_back(knot);
    }
    d.program = program;
    return d;
}

struct SlipRequest {
    const char* id;
    double kappa;
    double alpha;
};

void writeSlip(const std::filesystem::path& directory, const vehicle::ExtendedConfig& dry, std::ostream& summary) {
    std::ofstream slips(directory / "slip_samples.csv");
    std::ofstream signs(directory / "constitutive_signs.csv");
    slips.imbue(std::locale::classic());
    signs.imbue(std::locale::classic());
    slips << std::setprecision(17);
    signs << std::setprecision(17);
    csv(slips, "path", "sample", "wheel", "vx_mps", "vy_mps", "omega_rad_s", "vx_sign", "omega_sign", "kappa", "alpha_public_rad",
        "alpha_header_rad", "alpha_regularized_minus_header_rad", "fx_N", "fy_N", "wheel_power_W", "road_power_W", "relative_power_W",
        "dissipation_W", "dissipation_from_reported_force_W", "dissipation_from_closed_form_W", "tau_spin_Nm", "tau_minus_minus_reff_fx_Nm",
        "radius_couple_y_Nm", "fx_closed_N", "fy_closed_N", "brake_torque_Nm", "brake_dissipation_W", "spin_rhs_rad_s2", "total_fx_N", "total_fy_N");
    csv(signs, "law", "sample", "kappa", "alpha_rad", "fz_N", "mu_or_blank", "fx_N", "fy_N", "fx_sign", "fy_sign", "note");
    const bool reduction = zReductionApplies();
    summary << "z_closed_form_preconditions=" << (reduction ? "met" : "not_met") << '\n';
    const wc::FourWheelContact contact(contactDefinition());
    summary << "wheel_contact_configuration_sha256=" << contact.configurationSha256() << '\n';
    const SlipRequest requests[]{{"pure_longitudinal_positive", kSampleKappa, 0}, {"pure_longitudinal_negative", -kSampleKappa, 0},
                                 {"pure_sideslip", 0, kSampleAlpha}, {"combined", kSampleKappa, kSampleAlpha}};
    for (const auto& request : requests) {
        const double spin = kSampleSpeed * (1.0 + request.kappa) / kContactRadius;
        const double vy = -kSampleSpeed * std::tan(request.alpha);
        wc::ContactStage stage;
        stage.configurationSha256 = contact.configurationSha256();
        stage.stageId = request.id;
        stage.timeS = 0;
        stage.referenceMotion = wc::ReferenceMotion{"O", c::Vector3{0, 0, 0}, c::Vector3{kSampleSpeed, vy, 0}, c::Vector3{0, 0, 0}, c::Vector3{0, 0, 0}};
        const auto& geometry = contact.definition().component->geometry();
        for (std::size_t i = 0; i < 4; ++i)
            stage.wheels[i] = wc::WheelContactInput{static_cast<c::WheelId>(i), geometry.wheelCenterM[i], c::Vector3{0, 0, 0}, geometry.contactPointM[i], c::Vector3{0, 0, 1}, c::Vector3{1, 0, 0}, c::Vector3{0, 1, 0}, c::Vector3{0, 0, 0}, spin, c::Vector3{0, 0, 0}, 1000.0, 300.0, 240000.0};
        const auto result = contact.evaluate(stage);
        double maxFx = 0, maxFy = 0;
        for (std::size_t i = 1; i < 4; ++i) {
            maxFx = std::max(maxFx, std::abs(result.wheels[i].forceC.FxN - result.wheels[0].forceC.FxN));
            maxFy = std::max(maxFy, std::abs(result.wheels[i].forceC.FyN - result.wheels[0].forceC.FyN));
        }
        summary << "contact_wheel_spread_" << request.id << "_fx_N=" << maxFx << " fy_N=" << maxFy << '\n';
        for (const auto& wheel : result.wheels) {
            const double headerAlpha = std::atan2(-wheel.vyMps, wheel.vxMps);
            const double regularizedAlpha = std::atan2(-wheel.vyMps, std::max(std::abs(wheel.vxMps), 0.5));
            const ClosedForce closed = zClosed(wheel.normalLoadN, wheel.kappa, wheel.alphaPublicRad);
            const double slipNumerator = wheel.effectiveRadiusM * wheel.omegaRadS - wheel.vxMps;
            const double fromReported = wheel.forceC.FxN * slipNumerator - wheel.forceC.FyN * wheel.vyMps;
            const double fromClosed = closed.defined ? closed.fx * slipNumerator - closed.fy * wheel.vyMps : NAN;
            csv(slips, "wheel_contact", request.id, static_cast<int>(wheel.wheelId), wheel.vxMps, wheel.vyMps, wheel.omegaRadS, signOf(wheel.vxMps),
                signOf(wheel.omegaRadS), wheel.kappa, wheel.alphaPublicRad, headerAlpha, regularizedAlpha - headerAlpha, wheel.forceC.FxN,
                wheel.forceC.FyN, wheel.wheelPowerW, wheel.roadPowerW, wheel.relativePowerW, wheel.dissipationW, fromReported, fromClosed,
                wheel.tauSpinNm, wheel.tauSpinNm - (-wheel.effectiveRadiusM * wheel.forceC.FxN), wheel.radiusCoupleBNm[1],
                closed.defined ? closed.fx : NAN, closed.defined ? closed.fy : NAN, 0, 0, NAN, NAN, NAN);
        }
        const ClosedForce closed = zClosed(1000.0, request.kappa, request.alpha);
        csv(signs, "z_fixture_closed_form", request.id, request.kappa, request.alpha, 1000.0, "", closed.fx, closed.fy, signOf(closed.fx),
            signOf(closed.fy), "assumed_DES032_Z_not_extended_ice");
        const double axleFz = (dry.base.massKg + dry.payloadKg) * kGravity * dry.frontStaticLoadFraction;
        for (vehicle::RoadCondition road : {vehicle::RoadCondition::Dry, vehicle::RoadCondition::Ice}) {
            const double mu = dry.base.frictionCoefficient * roadFactor(road) *
                              temperatureGrip(dry.initialTireTemperatureK, dry.tireGripOptimalTemperatureK);
            if (request.alpha == 0.0) {
                const double fx = extendedAxleForce(mu, axleFz, dry.tireStiffnessN, request.kappa);
                csv(signs, std::string("extended_axle_tanh_") + roadName(road), request.id, request.kappa, request.alpha, axleFz, mu, fx, "absent",
                    signOf(fx), "absent", "longitudinal_law_only_no_lateral_tire_force");
            } else {
                csv(signs, std::string("extended_axle_tanh_") + roadName(road), request.id, request.kappa, request.alpha, axleFz, mu, "not_produced",
                    "absent", "absent", "absent", "combined_slip_is_outside_the_extended_axle_law");
            }
        }
    }
    for (double brake : {0.0, kPlanarBrake}) {
        cd::FourWheelPlanar planar(planarDefinition(brake));
        if (brake == 0)
            summary << "planar_configuration_sha256=" << planar.configurationSha256() << '\n';
        for (const auto& request : requests) {
            if (brake != 0 && std::string(request.id) != "combined")
                continue;
            cd::PlanarInitial initial;
            initial.timeS = 0;
            initial.vxBodyMps = kSampleSpeed;
            initial.vyBodyMps = -kSampleSpeed * std::tan(request.alpha);
            initial.yawRateRadS = 0;
            initial.XWorldM = 0;
            initial.YWorldM = 0;
            initial.yawUnwrappedRad = 0;
            const double spin = kSampleSpeed * (1.0 + request.kappa) / kContactRadius;
            for (std::size_t i = 0; i < 4; ++i) {
                initial.wheelAngleRelativeRad[i] = 0;
                initial.spinRelativeRadS[i] = spin;
            }
            const auto state = planar.initialize(initial);
            const auto stage = planar.evaluate(state, std::string(request.id) + (brake == 0 ? "-coast" : "-brake"));
            const auto& wheel = stage.contact.wheels[0];
            const ClosedForce closed = zClosed(wheel.normalLoadN, wheel.kappa, wheel.alphaPublicRad);
            const double slipNumerator = wheel.effectiveRadiusM * wheel.omegaRadS - wheel.vxMps;
            csv(slips, brake == 0 ? "component_planar" : "component_planar_brake", request.id, 0, wheel.vxMps, wheel.vyMps, wheel.omegaRadS,
                signOf(wheel.vxMps), signOf(wheel.omegaRadS), wheel.kappa, wheel.alphaPublicRad, std::atan2(-wheel.vyMps, wheel.vxMps),
                wheel.alphaPublicRad - std::atan2(-wheel.vyMps, wheel.vxMps), wheel.forceC.FxN, wheel.forceC.FyN, wheel.wheelPowerW, wheel.roadPowerW,
                wheel.relativePowerW, wheel.dissipationW, wheel.forceC.FxN * slipNumerator - wheel.forceC.FyN * wheel.vyMps,
                closed.defined ? closed.fx * slipNumerator - closed.fy * wheel.vyMps : NAN, wheel.tauSpinNm,
                wheel.tauSpinNm - (-wheel.effectiveRadiusM * wheel.forceC.FxN), wheel.radiusCoupleBNm[1], closed.defined ? closed.fx : NAN,
                closed.defined ? closed.fy : NAN, brake, stage.brakeDissipationW, stage.rhs[10], stage.totalForceB[0], stage.totalForceB[1]);
        }
    }
}

const CaseRun* findCase(const std::vector<CaseRun>& runs, const char* id) {
    for (const auto& run : runs)
        if (std::string(run.spec.id) == id)
            return &run;
    return nullptr;
}

void writeSummary(std::ostream& out, const std::vector<CaseRun>& runs, const std::string& sha) {
    const auto* dry = findCase(runs, "dry_steer_p003");
    out << std::setprecision(17);
    out << "# P2 numerical summary\n\n";
    out << "scientific_validation: unvalidated\n";
    out << "study_identity: not an RD72 study\n";
    out << "source_sha: " << sha << '\n';
    out << "lateral_publication_floor_mps: " << kLateralFloor << '\n';
    if (dry) {
        const auto& b = dry->bicycle;
        out << "mass_kg: " << b.mass << '\n';
        out << "lateral_a_m: " << b.a << " lateral_b_m: " << b.b << " lateral_wheelbase_m: " << (b.a + b.b) << '\n';
        out << "cf_N_per_rad: " << b.cf << " cr_N_per_rad: " << b.cr << " iz_kg_m2: " << b.inertia << '\n';
        out << "steady_understeer_rad_per_mps2: " << dry->steadyAtInitial.understeer << '\n';
        out << "steady_ay_at_20mps_p003_mps2: " << dry->steadyAtInitial.ay << '\n';
        const auto config = demo(dry->spec);
        out << "extended_wheelbase_m: " << config.wheelbaseM << " cg_height_m: " << config.cgHeightM
            << " front_static_fraction: " << config.frontStaticLoadFraction << '\n';
        out << "bicycle_static_front_fraction_b_over_L: " << (b.b / (b.a + b.b)) << '\n';
        out << "tracks_m: " << config.frontTrackM << " " << config.rearTrackM
            << " roll_stiffness_front_fraction: " << config.frontRollStiffnessFraction << '\n';
        out << "friction_coefficient: " << config.base.frictionCoefficient << " tire_stiffness_N: " << config.tireStiffnessN
            << " wheel_radius_m: " << config.base.wheelRadiusM << '\n';
        out << "road_factor_dry: " << roadFactor(vehicle::RoadCondition::Dry)
            << " road_factor_ice: " << roadFactor(vehicle::RoadCondition::Ice) << '\n';
        out << "road_factor_wet_not_run: " << roadFactor(vehicle::RoadCondition::Wet)
            << " road_factor_snow_not_run: " << roadFactor(vehicle::RoadCondition::Snow) << '\n';
    }
    out << "\n## Case residuals\n\n";
    for (const auto& run : runs) {
        out << run.spec.id << " status=" << statusName(run.final_.motion.status) << " time_s=" << run.final_.motion.timeS
            << " steps=" << run.steps << " substeps=" << run.final_.internalSubsteps << " stop=" << (run.stopReason.empty() ? "none" : run.stopReason)
            << " max_|ay-ay_ind|_mps2=" << run.maxAyError << " max_|r-r_ind|=" << run.maxYawError
            << " max_|vy-vy_ind|=" << run.maxVyError << " final_v=" << run.final_.motion.speedMps
            << " final_ay=" << run.final_.lateralAccelerationMps2 << " final_r=" << run.final_.yawRateRadS
            << " final_mu_f=" << run.final_.axles[0].effectiveFriction << " final_mu_r=" << run.final_.axles[1].effectiveFriction
            << '\n';
    }
    const auto pair = [&](const char* a, const char* b, const char* label) {
        const auto* left = findCase(runs, a);
        const auto* right = findCase(runs, b);
        if (!left || !right)
            return;
        double maxAy = 0, maxV = 0;
        const std::size_t n = std::min(left->samples.size(), right->samples.size());
        for (std::size_t i = 0; i < n; ++i) {
            maxAy = std::max(maxAy, std::abs(left->samples[i].ay - right->samples[i].ay));
            maxV = std::max(maxV, std::abs(left->samples[i].speed - right->samples[i].speed));
        }
        out << label << " max_|ay|_mps2=" << maxAy << " final_ay_delta=" << (left->final_.lateralAccelerationMps2 - right->final_.lateralAccelerationMps2)
            << " max_|v|_mps=" << maxV << " final_v_delta=" << (left->final_.motion.speedMps - right->final_.motion.speedMps)
            << " final_mu_front_delta=" << (left->final_.axles[0].effectiveFriction - right->final_.axles[0].effectiveFriction) << '\n';
    };
    out << "\n## Surface and steer contrasts\n\n";
    pair("dry_steer_p003", "ice_steer_p003", "coast_p003_dry_minus_ice");
    pair("dry_steer_0", "ice_steer_0", "coast_zero_dry_minus_ice");
    pair("dry_steer_m003", "ice_steer_m003", "coast_m003_dry_minus_ice");
    pair("dry_steer_p003_brake", "ice_steer_p003_brake", "brake_p003_dry_minus_ice");
    if (const auto* plus = findCase(runs, "dry_steer_p003"))
        if (const auto* minus = findCase(runs, "dry_steer_m003"))
            out << "dry_mirror_final_ay_sum=" << (plus->final_.lateralAccelerationMps2 + minus->final_.lateralAccelerationMps2)
                << " dry_mirror_final_yaw_sum=" << (plus->final_.yawRateRadS + minus->final_.yawRateRadS) << '\n';
    if (const auto* zero = findCase(runs, "dry_steer_0"))
        out << "dry_zero_steer_final_ay=" << zero->final_.lateralAccelerationMps2 << " final_yaw=" << zero->final_.yawRateRadS << '\n';
    out << "\nIsotropic mu_y:=mu_x is an internal screen only. A screen result is not a measured ice error.\n";
    out << "Missing calibration remains: no measured ice Magic Formula, no measured cornering stiffness, no measured load sensitivity.\n";
}

} // namespace

int main(int argc, char** argv) {
    std::cout.imbue(std::locale::classic());
    std::cerr.imbue(std::locale::classic());
    std::cout << std::setprecision(17);
    if (argc < 2) {
        std::cerr << "usage: p2_combined_grip_probe <output-dir> [source-sha]\n";
        return 2;
    }
    const std::filesystem::path directory = argv[1];
    const std::string sha = argc >= 3 ? argv[2] : "unknown";
    std::filesystem::create_directories(directory);
    const CaseSpec specs[]{{"dry_steer_p003", vehicle::RoadCondition::Dry, kSteer, 0},
                           {"ice_steer_p003", vehicle::RoadCondition::Ice, kSteer, 0},
                           {"dry_steer_0", vehicle::RoadCondition::Dry, 0, 0},
                           {"ice_steer_0", vehicle::RoadCondition::Ice, 0, 0},
                           {"dry_steer_m003", vehicle::RoadCondition::Dry, -kSteer, 0},
                           {"ice_steer_m003", vehicle::RoadCondition::Ice, -kSteer, 0},
                           {"dry_steer_p003_brake", vehicle::RoadCondition::Dry, kSteer, kBrake},
                           {"ice_steer_p003_brake", vehicle::RoadCondition::Ice, kSteer, kBrake}};
    std::vector<CaseRun> runs;
    int failures = 0;
    for (const auto& spec : specs) {
        try {
            runs.push_back(runCase(spec));
            std::cout << "case " << spec.id << " status=" << statusName(runs.back().final_.motion.status)
                      << " t=" << runs.back().final_.motion.timeS << " ay=" << runs.back().final_.lateralAccelerationMps2 << '\n';
        } catch (const std::exception& error) {
            ++failures;
            std::cerr << "case " << spec.id << " failed before a snapshot: " << error.what() << '\n';
        }
    }
    std::ofstream cases(directory / "cases.csv");
    std::ofstream trajectory(directory / "trajectory.csv");
    std::ofstream screens(directory / "friction_screen.csv");
    cases.imbue(std::locale::classic());
    trajectory.imbue(std::locale::classic());
    screens.imbue(std::locale::classic());
    cases << std::setprecision(17);
    trajectory << std::setprecision(17);
    screens << std::setprecision(17);
    csv(cases, "id", "road", "steer_rad", "brake_command", "phase", "status", "time_s", "accepted_public_steps", "internal_substeps",
        "stop_reason", "speed_mps", "ax_mps2", "ay_mps2", "yaw_rate_rad_s", "vy_mps", "ay_independent_mps2", "yaw_independent_rad_s",
        "vy_independent_mps", "kinematic_v_times_r_mps2", "front_fz_N", "rear_fz_N", "front_fx_N", "rear_fx_N", "front_mu_published",
        "rear_mu_published", "front_mu_independent", "rear_mu_independent", "front_left_fz_N", "front_right_fz_N", "rear_left_fz_N",
        "rear_right_fz_N", "front_omega_rad_s", "rear_omega_rad_s", "front_slip_ratio", "rear_slip_ratio", "front_slip_power_W",
        "rear_slip_power_W", "front_slip_power_residual_W", "rear_slip_power_residual_W", "front_brake_torque_Nm", "rear_brake_torque_Nm",
        "published_steer_rad");
    csv(trajectory, "id", "time_s", "speed_mps", "ay_mps2", "ay_independent_mps2", "yaw_rate_rad_s", "yaw_independent_rad_s", "vy_mps",
        "vy_independent_mps", "ax_mps2", "kinematic_v_times_r_mps2");
    csv(screens, "id", "phase", "mass_kg", "ay_published_mps2", "ay_independent_mps2", "ay_steady_mps2", "kinematic_v_times_r_mps2",
        "m_ay_published_N", "m_ay_independent_N", "m_ay_steady_N", "mu_front", "mu_rear", "fz_front_published_N", "fz_rear_published_N",
        "fz_front_static_N", "fz_rear_static_N", "sum_mu_fz_state_N", "sum_mu_fz_static_N", "fx_front_N", "fx_rear_N",
        "isotropic_circle_remaining_N", "abs_m_ay_minus_state_budget_N", "abs_steady_demand_minus_static_budget_N", "actual_scalar_screen",
        "steady_scalar_screen", "actual_circle_screen", "longitudinal_axle_screen", "mu_formula_residual_front", "mu_formula_residual_rear", "understeer_rad_per_mps2",
        "steady_denominator_m");
    for (const auto& run : runs) {
        writeState(cases, run, "initial", run.initial);
        writeState(cases, run, "final", run.final_);
        const double initialAy = run.samples.empty() ? 0 : run.samples.front().ayIndependent;
        const double finalAy = run.samples.empty() ? 0 : run.samples.back().ayIndependent;
        writeScreen(screens, run, "initial", run.initial, initialAy);
        writeScreen(screens, run, "final", run.final_, finalAy);
        for (const auto& sample : run.samples)
            csv(trajectory, run.spec.id, sample.time, sample.speed, sample.ay, sample.ayIndependent, sample.yaw, sample.yawIndependent, sample.vy,
                sample.vyIndependent, sample.ax, sample.kinematicAy);
    }
    std::ofstream summary(directory / "summary.md");
    summary.imbue(std::locale::classic());
    writeSummary(summary, runs, sha);
    try {
        if (!runs.empty())
            writeSlip(directory, demo(runs.front().spec), summary);
    } catch (const std::exception& error) {
        ++failures;
        summary << "slip_fixture_exception: " << error.what() << '\n';
        std::cerr << "slip fixture failed: " << error.what() << '\n';
    }
    summary << "probe_failures: " << failures << '\n';
    std::cout << "wrote " << directory << " failures=" << failures << '\n';
    return failures == 0 ? 0 : 1;
}
