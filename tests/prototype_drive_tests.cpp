#include "vehicle/prototype_dynamics.hpp"
#include "vehicle/component_dynamics.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <future>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <syncstream>
#include <type_traits>

namespace {
namespace c = vehicle::component;
namespace p = vehicle::prototype;
namespace f = vehicle::component_suspension;
namespace w = vehicle::wheel_contact;
using c::Range;
using c::Tensor3;
using c::Vector3;
constexpr const char* fixture = "task13 original assumed DES062 O2 and translated DES037 B; SI; full14q; Z100; no real-vehicle calibration";
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected, double tolerance = 1e-10) {
    if (!std::isfinite(actual) || std::abs(actual - expected) > tolerance * std::max(1., std::abs(expected))) {
        std::ostringstream s;
        s << std::setprecision(17) << "actual=" << actual << " expected=" << expected << " tolerance=" << tolerance;
        throw std::runtime_error(s.str());
    }
}
c::SourceRecord source(std::string unit, std::string domain = "full-1", std::string frame = "B", std::string point = "quantity_definition", std::size_t count = 1) {
    c::SourceRecord s;
    s.source = c::Source::Assumed;
    s.sourceReference = "inline:task13-DES062-O2-DES037-B";
    s.sourceHash = vehicle::common::sha256(fixture);
    s.applicableIdentity = "task13";
    s.sourceVersion = "1";
    s.originalUnits = s.siUnits = std::move(unit);
    s.conversionReference = "identity SI";
    s.frame = std::move(frame);
    s.referencePoint = std::move(point);
    s.quantityDefinition = "original assumed mathematical fixture";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original assumption";
    s.uncertainty = "missing";
    s.domainReference = std::move(domain);
    s.valueRangeSI.assign(count, {-1e8, 1e8});
    return s;
}
template <class T>
c::Parameter<T> parameter(T value, std::string unit, std::string frame = "B", std::string point = "quantity_definition") {
    const auto count = [&] { if constexpr (std::is_same_v<T, double>) return std::size_t(1); else return value.size(); }();
    return {value, source(unit, "full-1", frame, point, count)};
}
p::PrototypeAssembly assembly(bool asymmetric = true, double tilt = 0, bool withRotor = true) {
    p::ComponentCatalog catalog;
    p::AssemblyDefinition d{"task13", "general-geometry", "fixed", {}, {}, {}};
    const Tensor3 rotation{1, 0, 0, 0, std::cos(tilt), -std::sin(tilt), 0, std::sin(tilt), std::cos(tilt)};
    d.mounts.push_back({"body", "", parameter(p::identityRotation, "1", "B", "O"), parameter(Vector3{}, "m", "B", "O")});
    d.mounts.push_back({"carrier", "", parameter(rotation, "1", "B", "O"), parameter(Vector3{}, "m", "B", "O")});
    const Vector3 sprung = asymmetric ? Vector3{.5, 7. / 16, 27. / 40} : Vector3{.4, .2, 71. / 120};
    const std::array<Vector3, 4> points = asymmetric ? std::array<Vector3, 4>{{{2, 1, .3}, {2, -1, .3}, {-1, 1, .3}, {-1, -2, .3}}}
                                                     : std::array<Vector3, 4>{{{1.8, 1, .3}, {1.8, -.6, .3}, {-1, 1, .3}, {-1, -.6, .3}}};
    for (std::size_t i = 0; i < 5; ++i) {
        const auto id = "mass" + std::to_string(i);
        p::ComponentModel model;
        model.key = {id, "1"};
        model.kind = p::ComponentKind::Body;
        model.domain = {"full", "1", "mathematical fixture", "assumed"};
        auto mass = parameter(i == 0 ? (asymmetric ? 800. : 1200.) : 50., "kg", "F");
        mass.source->applicableIdentity = id;
        mass.source->domainReference = "full/1";
        model.parameters[p::ParameterId::MassKg] = {"kg", mass};
        catalog.importModels({model});
        catalog.importInstances({{id, model.key}});
        auto cg = parameter(i == 0 ? sprung : points[i - 1], "m", "F", "O_F");
        auto inertia = parameter(i == 0 ? (asymmetric ? Tensor3{500, 7, 9, 7, 1800, 11, 9, 11, 2000} : Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000})
                                        : (asymmetric || tilt != 0 ? Tensor3{3, 0, 0, 0, 3, 0, 0, 0, 3} : Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}),
                                 "kg*m^2", "F", "CG_F");
        cg.source->applicableIdentity = inertia.source->applicableIdentity = id;
        cg.source->domainReference = inertia.source->domainReference = "full/1";
        d.elements.push_back({id, id, "body", static_cast<p::MassGroup>(i), p::MassShape::Rigid, cg, inertia, std::nullopt});
    }
    for (std::size_t i = 0; i < 4; ++i) {
        auto center = points[i];
        Vector3 contact{center[0], center[1], 0};
        const auto local = [&](Vector3 v) { return Vector3{v[0], std::cos(tilt) * v[1] + std::sin(tilt) * v[2], -std::sin(tilt) * v[1] + std::cos(tilt) * v[2]}; };
        d.wheels[i] = {"carrier", parameter(local(center), "m", "carrier", "O_carrier"), parameter(local(contact), "m", "carrier", "O_carrier"),
                       parameter(.3, "m", "carrier", "O_carrier"), parameter(.32, "m", "carrier", "O_carrier"), parameter(2., "kg*m^2", "carrier", "O_carrier"), std::nullopt};
        if (withRotor)
            d.wheels[i].rotor = p::RotorPartition{parameter(45., "kg", "carrier", "O_carrier"), parameter(1., "kg*m^2", "carrier", "O_carrier")};
    }
    return p::PrototypeAssembly(catalog, d);
}
f::TimeFunction constant(double value = 0) {
    f::TimeFunction t;
    t.kind = f::FunctionKind::Constant;
    t.constant = value;
    return t;
}
f::TimeFunction pulse(double amplitude, double duration, unsigned power = 4) {
    f::TimeFunction t;
    t.kind = f::FunctionKind::SinePowerPulse;
    t.amplitude = amplitude;
    t.durationS = duration;
    t.startS = 0;
    t.power = power;
    return t;
}
void bindProgram(f::FullDefinition& d) {
    auto& program = *d.program;
    program.quantitySources.clear();
    program.quantitySources["timeS.lo"] = program.quantitySources["timeS.hi"] = source("s", "full-1", "W");
    const auto bind = [&](const std::string& path, const f::TimeFunction& time, std::string unit, std::string frame, std::string point) {
        const auto put = [&](std::string field, std::string u) { program.quantitySources[path + "." + field] = source(u, "full-1", frame, point); };
        switch (*time.kind) {
        case f::FunctionKind::Constant:
            put("constant", unit);
            break;
        case f::FunctionKind::SinePowerPulse:
            put("amplitude", unit);
            put("startS", "s");
            put("durationS", "s");
            put("power", "1");
            break;
        case f::FunctionKind::QuinticHermiteSegments:
            for (std::size_t i = 0; i < time.segments.size(); ++i) {
                const auto segment = "segments[" + std::to_string(i) + "].";
                put(segment + "startS", "s");
                put(segment + "endS", "s");
                for (const auto* end : {"left", "right"}) {
                    put(segment + end + ".value", unit);
                    put(segment + end + ".first", unit + "/s");
                    put(segment + end + ".second", unit + "/s^2");
                }
            }
            break;
        }
    };
    for (std::size_t i = 0; i < 4; ++i) {
        const auto path = "wheels[" + std::to_string(i) + "].";
        const auto& wheel = program.wheels[i];
        bind(path + "steerRad", wheel.steerRad, "rad", "B", "quantity_definition");
        bind(path + "driveTorqueNm", wheel.driveTorqueNm, "N*m", "B", "quantity_definition");
        bind(path + "brakeMagnitudeNm", wheel.brakeMagnitudeNm, "N*m", "B", "quantity_definition");
        bind(path + "roadHeightM", wheel.roadHeightM, "m", "W", "quantity_definition");
        for (std::size_t j = 0; j < 2; ++j)
            bind(path + "roadTangentVelocityWorldMps[" + std::to_string(j) + "]", wheel.roadTangentVelocityWorldMps[j], "m/s", "W", "quantity_definition");
    }
    if (*program.aero.mode == f::AeroMode::PrescribedBodyFixedWrench)
        for (std::size_t j = 0; j < 3; ++j) {
            bind("aero.forceB[" + std::to_string(j) + "]", program.aero.forceB[j], "N", "B", program.aero.referencePointId);
            bind("aero.momentAtPointBNm[" + std::to_string(j) + "]", program.aero.momentAtPointBNm[j], "N*m", "B", program.aero.referencePointId);
        }
}
f::FullDefinition definition(bool asymmetric = true, double damping = 2000) {
    f::FullDefinition d;
    d.schema = p::dynamicsSchema;
    d.configurationId = "task13-mechanical";
    d.kinematicsContract = p::dynamicsKinematics;
    d.massContract = p::dynamicsMass;
    d.suspensionContract = f::suspensionContract;
    d.rotorContract = f::rotorContract;
    d.otherMechanicalLosses = "explicitly-disabled-1";
    d.kinematicsSource = d.massSource = d.suspensionSource = d.rotorSource = source("1");
    d.gravityMps2 = parameter(asymmetric ? 10. : 9.80665, "m/s^2", "W");
    d.crossPreloadN = parameter(asymmetric ? -2000. : 0., "N");
    d.ownership = {"state_radial", "wheel_center_carrier_spin_projection", "eliminated_audit_only", "absent", "disabled"};
    w::ContactDefinition contact;
    contact.schema = w::configSchema;
    contact.configurationId = "task13-contact";
    contact.assembly = assembly(asymmetric);
    contact.lowSpeedContract = w::lowSpeedContract;
    contact.kinematicsContract = w::kinematicsContract;
    contact.radiusWrenchContract = w::radiusWrenchContract;
    contact.vEpsilonMps = {.5, source("m/s", "contact-contract/1", "C", "contact_reference_line")};
    contact.kinematicsSource = contact.radiusClosureSource = source("1", "contact-contract/1");
    const std::string zeros = "PDX2 PDX3 PEX1 PEX2 PEX3 PEX4 PKX2 PKX3 PHX1 PHX2 PVX1 PVX2 RBX2 RBX3 REX1 REX2 RHX1 PTX1 PTX2 PTX3 PDY2 PDY3 PEY1 PEY2 PEY3 PEY4 PKY3 PHY1 PHY2 PHY3 PVY1 PVY2 PVY3 PVY4 RBY2 RBY3 REY1 REY2 RHY1 RHY2 RVY1 RVY2 RVY3 RVY4 RVY5 RVY6 PTY1 PTY2 PEY5 PKY5 PKY6 PKY7 PPY1 PPY2 PPY3 PPY4 PPY5 RBY4";
    const std::string ones = "PCX1 PDX1 PKX1 RBX1 RCX1 PCY1 PDY1 PKY2 RBY1 RCY1 LFZO LCX LMUX LEX LKX LHX LVX LGAX LCY LMUY LEY LKY LKYG LHY LVY LGAY LTR LRES LGAZ LXAL LYKA LVYKA LS LSGKP LSGAL LGYR LMX LVMX LMY";
    for (std::size_t i = 0; i < 4; ++i) {
        w::TireDefinition tire;
        tire.wheelId = static_cast<c::WheelId>(i);
        tire.identity = "task13";
        tire.model = vehicle::tire::TireModel{};
        tire.model->provenance = "assumed";
        tire.model->sourceFrame = w::canonicalSide;
        tire.model->sourceSchema = tire.coefficientConvention = w::coefficientConvention;
        tire.canonicalSide = w::canonicalSide;
        tire.installationWheelIds = {c::WheelId::FL, c::WheelId::FR, c::WheelId::RL, c::WheelId::RR};
        for (const auto& [names, value] : {std::pair{zeros, 0.}, std::pair{ones, 1.}, std::pair{std::string("PKY1"), -1.}, std::pair{std::string("PKY4"), 2.}, std::pair{std::string("FNOMIN"), 1000.}}) {
            std::istringstream stream(names);
            std::string name;
            while (stream >> name)
                w::bindCoefficient(tire, name, value);
        }
        tire.source = source(std::string(w::coefficientConvention), "Z/1", "C", "P", 100);
        tire.domain = w::ContactDomain{"Z", "1", "task13", fixture, "assumed", Range{100, 10000}, Range{0, 60}, Range{-10, 10}, Range{-200, 200}, Range{-2, 2}, Range{-.6, .6}, Range{-.3, .3}, Range{280, 350}, Range{180000, 300000}, Range{.1, .6}, Range{.1, .6}};
        contact.wheels[i] = tire;
        auto& wheel = d.wheels[i];
        wheel.wheelId = static_cast<c::WheelId>(i);
        wheel.springRateNpm = parameter(asymmetric ? 100000. : 40000., "N/m");
        wheel.damperNspm = parameter(damping, "N*s/m");
        wheel.radialRateNpm = parameter(asymmetric ? 1000000. : 200000., "N/m");
        wheel.radialDamperNspm = parameter(0., "N*s/m");
        wheel.installationLengthM = parameter(.5, "m");
        wheel.rotorMassKg = parameter(45., "kg");
        wheel.rotorTransverseInertiaKgM2 = parameter(1., "kg*m^2");
        wheel.temperatureK = parameter(300., "K");
        wheel.pressurePa = parameter(240000., "Pa");
    }
    d.contact = contact;
    f::FullDomain domain;
    domain.version = "full-1";
    domain.source = source("1", "full-1", "B/W");
    domain.timeS = Range{0, 10};
    for (std::size_t i = 0; i < 14; ++i) {
        domain.q[i] = Range{-10000, 10000};
        domain.v[i] = Range{-200, 200};
    }
    for (auto i : {0, 1}) {
        domain.q[i] = Range{-1000, 1000};
        domain.v[i] = Range{-60, 60};
    }
    for (auto i : {3, 6, 7, 8, 9}) {
        domain.q[i] = Range{0, 2};
        domain.v[i] = Range{-2, 2};
    }
    for (auto i : {4, 5}) {
        domain.q[i] = Range{-.08, .08};
        domain.v[i] = Range{-1, 1};
    }
    domain.v[2] = Range{-1.5, 1.5};
    for (std::size_t i = 0; i < 4; ++i) {
        domain.lM[i] = Range{-.08, .08};
        domain.ldotMps[i] = Range{-2, 2};
        domain.springCompressionM[i] = Range{0, .2};
        domain.radialCompressionM[i] = Range{0, .036};
        domain.currentRadiusM[i] = Range{.1, .6};
        domain.normalLoadN[i] = Range{100, 10000};
        domain.spinRelativeRadS[i] = Range{-200, 200};
    }
    domain.steerRad = Range{-.15, .15};
    domain.steerRateRadS = Range{-.5, .5};
    domain.steerAccelerationRadS2 = Range{-2, 2};
    domain.roadHeightM = Range{-.03, .03};
    domain.roadRateMps = Range{-.5, .5};
    domain.roadTangentVelocityMps = Range{-5, 5};
    domain.driveTorqueNm = Range{-1000, 1000};
    domain.brakeMagnitudeNm = Range{0, 1000};
    domain.aeroForceComponentN = domain.aeroMomentComponentNm = Range{-10000, 10000};
    d.domain = domain;
    f::FullDP54Settings solver;
    solver.integratorContract = f::integratorContract;
    solver.source = source("1", "full-1", "B/W");
    solver.relativeTolerance = 1e-10;
    solver.positionAbsoluteToleranceM = 1e-13;
    solver.angleAbsoluteToleranceRad = 1e-14;
    solver.linearVelocityAbsoluteToleranceMps = solver.angularVelocityAbsoluteToleranceRadS = 1e-11;
    solver.workAbsoluteToleranceJ = 1e-10;
    solver.initialInternalStepS = solver.maxInternalStepS = .004;
    solver.safetyFactor = .9;
    solver.minimumFactor = .1;
    solver.maximumFactor = 2;
    solver.maxTrials = 4096;
    solver.maxConsecutiveRejected = 20;
    solver.resolutionDivisor = 1;
    solver.rateTimeScaleS = solver.rateCoordinateScaleM = solver.rateCoordinateScaleRad = 1;
    solver.rateLinearVelocityScaleMps = solver.rateAngularVelocityScaleRadS = 100;
    solver.eventSpinToleranceRadS = 1e-8;
    solver.eventTimeToleranceS = 1e-10;
    solver.eventMaxIterations = 64;
    solver.scratchLimitBytes = 8388608;
    solver.trialLimitBytes = 2097152;
    d.solver = solver;
    f::FullProgram program;
    program.version = f::programContract;
    program.source = source("1", "full-1", "B/W");
    program.timeS = Range{0, 10};
    program.aero.mode = f::AeroMode::Disabled;
    for (auto& wheel : program.wheels) {
        wheel.steerRad = wheel.driveTorqueNm = wheel.brakeMagnitudeNm = wheel.roadHeightM = constant();
        wheel.roadTangentVelocityWorldMps = {constant(), constant()};
    }
    d.program = program;
    bindProgram(d);
    return d;
}
f::FullInitial initial(const p::PrototypeDynamics& model, double speed = 0, double modeAmplitude = 0) {
    const auto& a = *model.definition().contact->assembly;
    f::FullInitial s;
    s.mode = speed != 0 || modeAmplitude != 0 ? f::InitialMode::CheckedDynamic : f::InitialMode::ReferenceEquilibrium;
    s.timeS = parameter(0., "s", "W", "initial_state");
    s.excitationScaleJ = parameter(modeAmplitude != 0 ? 1.666852041348261 : 1., "J", "W", "initial_state");
    for (std::size_t i = 0; i < 14; ++i) {
        const bool length = i < 2 || i == 3 || (i >= 6 && i < 10);
        double q = i < 2 ? a.total().cgM[i] : 0, v = i == 0 ? speed : 0;
        if (i == 3)
            q = a.groups()[0].cgM[2] + modeAmplitude;
        if (i >= 6 && i < 10)
            q = a.groups()[i - 5].cgM[2] + .17059704707229228 * modeAmplitude;
        if (i >= 10)
            v = speed / .32;
        s.q[i] = parameter(q, length ? "m" : "rad", "W", "initial_state");
        s.v[i] = parameter(v, length ? "m/s" : "rad/s", "W", "initial_state");
    }
    return s;
}
template <class Action>
void rejects(Action action, f::ErrorCode expected) {
    try {
        action();
    } catch (const f::FullError& e) {
        require(e.code() == expected, std::string("wrong error: ") + e.what());
        std::cout << "rejected code=" << f::errorCodeName(e.code()) << " path=" << e.fieldPath() << " stage=" << e.context().stageId << '\n';
        return;
    }
    throw std::runtime_error("expected typed rejection");
}
void generalStatic() {
    const p::PrototypeDynamics model(definition());
    const auto state = model.initialize(initial(model));
    const auto stage = model.evaluate(state, "general-static");
    const std::array<double, 4> normals{3000, 2000, 4000, 1000}, springs{2500, 1500, 3500, 500};
    near(state.y[0], .5);
    near(state.y[1], .3);
    near(stage.gravityEnergyJ, 6000);
    for (std::size_t i = 0; i < 4; ++i) {
        near(stage.normalLoadN[i], normals[i]);
        near(stage.springForceN[i], springs[i]);
        near(model.preload().springCompressionM[i], springs[i] / 100000.);
        near(model.preload().radialCompressionM[i], normals[i] / 1000000.);
        near(stage.contact.wheels[i].normalLoadN, normals[i]);
        near(stage.kinematics.W[i].positionWorldM[0], i < 2 ? 2. : -1.);
        std::cout << "static wheel=" << i << " N=" << stage.normalLoadN[i] << " spring=" << stage.springForceN[i] << '\n';
    }
    near(stage.kinematics.O.positionWorldM[0], 0);
    near(stage.kinematics.O.positionWorldM[1], 0);
    for (double value : stage.acceleration)
        near(value, 0);
    std::cout << "general_cg=" << state.y[0] << ',' << state.y[1] << " gravity_J=" << stage.gravityEnergyJ << " config=" << model.configurationSha256() << '\n';
}
void rotatedCarrier() {
    auto d = definition();
    d.contact->assembly = assembly(true, .02);
    const p::PrototypeDynamics model(d);
    const auto s = model.initialize(initial(model));
    const auto e = model.evaluate(s, "tilted-carrier");
    near(e.massMatrix[10 * 18 + 14], 2 * std::sin(.02));
    near(e.kinematics.axleWorld[0][1], std::cos(.02));
    near(e.kinematics.axleWorld[0][2], std::sin(.02));
    near(e.normalLoadN[0], 3000);
    std::cout << "spin_steer_mass=" << e.massMatrix[10 * 18 + 14] << " expected=" << 2 * std::sin(.02) << '\n';
}
void prescribedWork() {
    auto d = definition();
    const auto original = assembly(true, .02);
    auto geometry = std::get<p::AssemblyDefinition>(original.input());
    for (auto& element : geometry.elements)
        if (element.group != p::MassGroup::Sprung) {
            (*element.localCgM.value)[0] += .02;
            (*element.localCgM.value)[1] += .01;
        }
    d.contact->assembly = p::PrototypeAssembly(original.catalog(), geometry);
    d.domain->timeS = d.program->timeS = Range{0, .1};
    f::TimeFunction steering;
    steering.kind = f::FunctionKind::QuinticHermiteSegments;
    steering.segments = {{0, .1, {0, .1, 1}, {.015, .2, 1}}};
    d.program->wheels[0].steerRad = steering;
    d.program->wheels[0].roadHeightM = pulse(.0001, .1, 2);
    d.wheels[0].radialDamperNspm = parameter(500., "N*s/m");
    for (auto& wheel : d.program->wheels)
        wheel.driveTorqueNm = constant(1);
    d.program->aero.mode = f::AeroMode::PrescribedBodyFixedWrench;
    d.program->aero.referencePointId = "S";
    d.program->aero.pointB = parameter(Vector3{.5, 7. / 16, 27. / 40}, "m", "B", "S");
    for (std::size_t j = 0; j < 3; ++j) {
        d.program->aero.forceB[j] = constant(j == 0 ? 100 : j == 2 ? -20
                                                                   : 0);
        d.program->aero.momentAtPointBNm[j] = constant(0);
    }
    bindProgram(d);
    const p::PrototypeDynamics model(d);
    auto state = model.initialize(initial(model, 3.2));
    const auto start = model.evaluate(state, "offset-port-anchor");
    near(start.kinematics.S.linearVelocityWorldMps[0], 3.20005);
    near(start.kinematics.S.linearVelocityWorldMps[1], -.0001);
    near(start.ledgerPowerW[1], 320.005);
    near(start.massMatrix[10 * 18 + 14], 2 * std::sin(.02));
    for (unsigned i = 1; i <= 20; ++i)
        state = model.advance(state, {"prescribed-ports", i * .001}).finalState;
    const auto end = model.evaluate(state, "prescribed-ports-end");
    require(state.y[28] > 0 && state.y[29] != 0 && state.y[33] != 0 && state.y[34] != 0 && state.y[36] > 0, "prescribed work ledgers did not evolve");
    require(std::abs(end.energyResidualJ) <= .001 * std::max({1., state.excitationScaleJ, state.y[37]}), "prescribed input work failed closure");
    std::cout << "general_offset_vS=" << start.kinematics.S.linearVelocityWorldMps[0] << ',' << start.kinematics.S.linearVelocityWorldMps[1]
              << " aero_power_anchor=" << start.ledgerPowerW[1] << " Wdrive=" << state.y[28] << " Waero=" << state.y[29] << " Wsteer=" << state.y[33] << " Wroad=" << state.y[34] << " Dradial=" << state.y[36] << " residual_J=" << end.energyResidualJ << '\n';
}
struct Row {
    f::FullState state;
    f::FullStage stage;
};
struct Run {
    std::vector<Row> samples;
    unsigned accepted{};
    double maxH{};
};
Run run(f::FullDefinition d, bool mode, unsigned divisor, std::string label) {
    d.solver->resolutionDivisor = divisor;
    d.solver->initialInternalStepS = d.solver->maxInternalStepS = .004 / divisor;
    const p::PrototypeDynamics model(d);
    auto state = model.initialize(initial(model, mode ? 0 : 3.2, mode ? .005 : 0));
    const double expectedInitialEnergy = 8101.695949673813 + (mode ? 1.666852041348261 : 7568.);
    near(state.E0J, expectedInitialEnergy);
    std::vector<Row> rows;
    const char* channel = std::getenv("TASK13_QA_CHANNEL");
    const std::string channelName = channel ? channel : "direct";
    require(channelName == "direct" || channelName == "ctest" || channelName == "mutation", "unknown QA artifact channel");
    const auto dir = std::filesystem::path(TASK13_EVIDENCE_DIR) / channelName;
    std::filesystem::create_directories(dir);
    std::ofstream csv(dir / (label + ".csv"));
    std::ofstream steps(dir / (label + "-steps.csv"));
    steps << std::setprecision(17) << "time_s,h_s,error_norm\n";
    require(bool(csv), "cannot create trajectory evidence");
    csv << std::setprecision(17) << "t";
    for (std::size_t i = 0; i < 38; ++i)
        csv << ",y" << i;
    csv << ",N_FL,N_FR,N_RL,N_RR,K,U,E,residual,accepted,rejected,min_h,max_h\n";
    double maxResidual = 0, analyticError = 0, maxPitch = 0, maxLoadChange = 0, minH = 1, maxH = 0;
    unsigned accepted = 0, rejected = 0;
    for (unsigned sample = 0; sample <= 500; ++sample) {
        auto stage = model.evaluate(state, label + "-sample");
        const double energy = stage.kineticEnergyJ + stage.gravityEnergyJ + stage.springEnergyJ + stage.radialEnergyJ;
        const double work = state.y[28] + state.y[29] + state.y[30] + state.y[33] + state.y[34];
        const double loss = state.y[31] + state.y[32] + state.y[35] + state.y[36];
        const double residual = energy - expectedInitialEnergy - work + loss;
        maxResidual = std::max(maxResidual, std::abs(residual) / std::max({1., state.excitationScaleJ, state.y[37]}));
        maxPitch = std::max(maxPitch, std::abs(state.y[5]));
        maxLoadChange = std::max(maxLoadChange, std::abs(stage.normalLoadN[0] - 3432.3275));
        if (mode) {
            const double z = .005 * std::cos(10.516038245953704 * state.timeS), vz = -.005 * 10.516038245953704 * std::sin(10.516038245953704 * state.timeS);
            analyticError = std::max({analyticError, std::abs(state.y[3] - 71. / 120 - z), std::abs(state.y[17] - vz)});
            for (std::size_t i = 0; i < 4; ++i) {
                near(state.y[6 + i] - .3, .17059704707229228 * z, .001);
                near(state.y[20 + i], .17059704707229228 * vz, .001);
                near(stage.normalLoadN[i], 3432.3275 - 200000 * .17059704707229228 * z, .001);
            }
        }
        csv << state.timeS;
        for (double y : state.y)
            csv << ',' << y;
        for (double normal : stage.normalLoadN)
            csv << ',' << normal;
        csv << ',' << stage.kineticEnergyJ << ',' << stage.potentialEnergyJ << ',' << energy << ',' << residual << ',' << accepted << ',' << rejected << ',' << minH << ',' << maxH << '\n';
        rows.push_back({state, stage});
        if (sample == 500)
            break;
        const auto advance = model.advance(state, {label, .02 * (sample + 1)});
        for (const auto& step : advance.acceptedSteps)
            steps << step.timeS << ',' << step.stepS << ',' << step.errorNorm << '\n';
        require(advance.outcome == f::Outcome::TargetReached, "unexpected stop boundary");
        state = advance.finalState;
        accepted += advance.acceptedInternalSteps;
        rejected += advance.rejectedTrials;
        minH = std::min(minH, advance.minInternalStepS);
        maxH = std::max(maxH, advance.maxInternalStepS);
    }
    require(maxResidual <= .001 && analyticError <= .001, "energy or analytic gate");
    if (!mode)
        require(maxPitch > 1e-5 && maxLoadChange > 1., "source failed to excite real pitch/load");
    std::osyncstream(std::cout) << std::setprecision(17) << "run=" << label << " configuration=" << model.configurationSha256() << " initial=" << rows.front().state.initialStateSha256 << " accepted=" << accepted << " rejected=" << rejected << " min_h=" << minH << " max_h=" << maxH << " energy_normalized_max=" << maxResidual << " analytic_max=" << analyticError << " pitch_max=" << maxPitch << " load_change_max=" << maxLoadChange << '\n';
    require(bool(csv) && bool(steps), "trajectory evidence write failed");
    return {std::move(rows), accepted, maxH};
}
void coupledPitch() {
    std::array<std::future<Run>, 6> pending;
    unsigned index = 0;
    for (bool mode : {true, false}) {
        for (unsigned divisor : {1, 2, 4}) {
            pending[index++] = std::async(std::launch::async, [mode, divisor] {
                auto d = definition(false, mode ? 0 : 2000);
                if (!mode) {
                    for (auto& wheel : d.program->wheels)
                        wheel.driveTorqueNm = pulse(80, 2);
                    bindProgram(d);
                }
                return run(std::move(d), mode, divisor, std::string(mode ? "mode-" : "drive-") + std::to_string(divisor));
            });
        }
    }
    index = 0;
    for (bool mode : {true, false}) {
        std::vector<Run> levels;
        for (unsigned i = 0; i < 3; ++i)
            levels.push_back(pending[index++].get());
        double coarseDifference = 0, fineDifference = 0;
        require(levels[0].accepted < levels[1].accepted && levels[1].accepted < levels[2].accepted && levels[0].maxH > levels[1].maxH && levels[1].maxH > levels[2].maxH, "actual internal steps did not refine");
        for (std::size_t i = 0; i < levels[0].samples.size(); ++i) {
            for (std::size_t j = 0; j < 38; ++j) {
                const double a = levels[0].samples[i].state.y[j], b = levels[1].samples[i].state.y[j], c = levels[2].samples[i].state.y[j];
                coarseDifference = std::max(coarseDifference, std::abs(a - b) / std::max(1., std::abs(b)));
                fineDifference = std::max(fineDifference, std::abs(b - c) / std::max(1., std::abs(c)));
            }
            for (std::size_t j = 0; j < 4; ++j)
                near(levels[1].samples[i].stage.normalLoadN[j], levels[2].samples[i].stage.normalLoadN[j], .01);
            near(levels[1].samples[i].stage.energyJ, levels[2].samples[i].stage.energyJ, .01);
        }
        require(fineDifference <= .01, "last two resolutions exceed1percent");
        std::cout << "refinement case=" << (mode ? "closed-mode" : "drive-unload") << " coarse_difference=" << coarseDifference << " fine_difference=" << fineDifference << " threshold=.01\n";
    }
}
void lateRejectedStage() {
    auto d = definition(false, 0);
    for (auto& wheel : d.program->wheels)
        wheel.driveTorqueNm = constant(1);
    bindProgram(d);
    d.solver->initialInternalStepS = 1e-6;
    d.solver->maxTrials = 1;
    const p::PrototypeDynamics model(d);
    const auto state = model.initialize(initial(model, 0, .005));
    const auto before = state;
    const auto prefix = model.trial(state, 1e-6, "legal-prefix");
    require(prefix.errorNorm <= 1 && prefix.state5.y != state.y && prefix.state5.y[28] > 0, "private prefix did not evolve work");
    for (unsigned repeat = 0; repeat < 3; ++repeat) {
        try {
            (void)model.advance(state, {"late-failure", .002});
            throw std::runtime_error("budget accepted");
        } catch (const f::FullError& e) {
            require(e.code() == f::ErrorCode::StepExhausted && e.context().uncommittedAcceptedInternalSteps == 1 && e.context().uncommittedCandidateTimeS > 0, "failure was not late");
            require(state == before, "public state/work/anchor changed on failure");
            std::cout << "late_rejection repeat=" << repeat << " accepted_private=" << e.context().uncommittedAcceptedInternalSteps << " private_t=" << *e.context().uncommittedCandidateTimeS << " all_state_equal=true\n";
        }
    }
    std::cout << "private_drive_work_J=" << prefix.state5.y[28] << '\n';
}
void contactBoundaries() {
    auto lift = definition(false);
    lift.program->wheels[0].roadHeightM = constant(-.02);
    bindProgram(lift);
    const p::PrototypeDynamics lifted(lift);
    auto bad = initial(lifted);
    bad.mode = f::InitialMode::CheckedDynamic;
    rejects([&] { (void)lifted.initialize(bad); }, f::ErrorCode::LiftUnsupported);
    auto limit = definition();
    limit.domain->normalLoadN[0] = Range{100, 3000};
    const p::PrototypeDynamics bounded(limit);
    auto at = bounded.initialize(initial(bounded));
    near(bounded.evaluate(at, "load-boundary").normalLoadN[0], 3000);
    at.y[6] -= 1e-6;
    rejects([&] { (void)bounded.evaluate(at, "above-load-boundary"); }, f::ErrorCode::ContactFailure);
}
void cleanRerun() {
    auto d = definition(false, 0);
    for (auto& wheel : d.program->wheels)
        wheel.driveTorqueNm = constant(1);
    bindProgram(d);
    const p::PrototypeDynamics clean(d);
    const auto restored = clean.initialize(initial(clean, 0, .005));
    const auto a = clean.advance(restored, {"clean-rerun", .002});
    const auto b = clean.advance(restored, {"clean-rerun", .002});
    require(a.finalState == b.finalState, "clean replay differs after repeated rejection");
    near(clean.evaluate(restored, "restored").normalLoadN[0], 3432.3275 - 200000 * .17059704707229228 * .005);
}
void lateLoadRejection() {
    auto d = definition();
    d.solver->initialInternalStepS = 1e-6;
    d.domain->normalLoadN[0] = Range{100, 3000};
    for (auto& wheel : d.program->wheels)
        wheel.driveTorqueNm = constant(1);
    d.program->wheels[0].roadHeightM = pulse(.0019, .025, 2);
    d.program->wheels[0].roadHeightM.startS = 1e-5;
    bindProgram(d);
    const p::PrototypeDynamics model(d);
    const auto state = model.initialize(initial(model, 3.2));
    const auto before = state;
    const auto prefix = model.trial(state, 1e-6, "physical-failure-prefix");
    require(prefix.state5.y[28] > 0 && prefix.errorNorm <= 1, "physical failure prefix did not integrate work");
    try {
        (void)model.advance(state, {"late-load-boundary", .002});
        throw std::runtime_error("physical domain failure accepted");
    } catch (const f::FullError& e) {
        require(e.code() == f::ErrorCode::ContactFailure && e.fieldPath() == "wheels[0].normalLoadN" && e.wheelId() == c::WheelId::FL, "wrong late physical failure");
        require(e.context().uncommittedAcceptedInternalSteps > 0 && e.context().uncommittedCandidateTimeS >= 1e-5 && state == before, "late physical failure leaked state/work");
        std::cout << "late_physical_rejection code=" << f::errorCodeName(e.code()) << " stage=" << e.context().stageId << " private_t=" << *e.context().uncommittedCandidateTimeS << " private_accepted=" << e.context().uncommittedAcceptedInternalSteps << " legal_prefix_work_J=" << prefix.state5.y[28] << " all_state_equal=true\n";
    }
}
void rejectedStage() {
    lateRejectedStage();
    contactBoundaries();
    lateLoadRejection();
    cleanRerun();
}
void invalidInputs() {
    auto d = definition();
    d.wheels[0].springRateNpm.value = std::numeric_limits<double>::quiet_NaN();
    rejects([&] { (void)p::PrototypeDynamics(d); }, f::ErrorCode::NonFiniteInput);
    d = definition();
    d.wheels[0].springRateNpm.source->siUnits = "N/mm";
    rejects([&] { (void)p::PrototypeDynamics(d); }, f::ErrorCode::InvalidUnits);
    d = definition();
    d.wheels[0].springRateNpm.source->frame = "W";
    rejects([&] { (void)p::PrototypeDynamics(d); }, f::ErrorCode::InvalidUnits);
    d = definition();
    d.contact->assembly = assembly(true, 0, false);
    rejects([&] { (void)p::PrototypeDynamics(d); }, f::ErrorCode::MissingRotorPartition);
    d = definition();
    d.wheels[0].rotorMassKg.value = 44;
    rejects([&] { (void)p::PrototypeDynamics(d); }, f::ErrorCode::UnsupportedRotor);
    d = definition();
    d.ownership.oldTransfer = "enabled";
    rejects([&] { (void)p::PrototypeDynamics(d); }, f::ErrorCode::OwnershipViolation);
    const p::PrototypeDynamics model(definition());
    auto s = model.initialize(initial(model));
    s.configurationSha256[0] = s.configurationSha256[0] == '0' ? '1' : '0';
    rejects([&] { (void)model.advance(s, {"stale-config", .001}); }, f::ErrorCode::ConfigurationMismatch);
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    std::cout << std::setprecision(17);
    try {
        const std::string selector = argv[1];
        if (selector == "general_static")
            generalStatic();
        else if (selector == "rotated_carrier")
            rotatedCarrier();
        else if (selector == "prescribed_work")
            prescribedWork();
        else if (selector == "coupled_pitch")
            coupledPitch();
        else if (selector == "rejected_stage")
            rejectedStage();
        else if (selector == "invalid_inputs")
            invalidInputs();
        else
            return 2;
        std::cout << "prototype_drive." << selector << " PASS assumed_engineering_only=true\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
