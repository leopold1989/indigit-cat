#include "vehicle/prototype_dynamics.hpp"
#include "vehicle/prototype_powertrain.hpp"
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
constexpr const char* fixture = "task14 original assumed DES062 O2 and translated DES037 B; SI; full14q; Z100; no real-vehicle calibration";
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
    s.sourceReference = "inline:task14-DES062-O2-DES037-B";
    s.sourceHash = vehicle::common::sha256(fixture);
    s.applicableIdentity = "task14";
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
    p::AssemblyDefinition d{"task14", "general-geometry", "fixed", {}, {}, {}};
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
    d.configurationId = "task14-mechanical";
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
    contact.configurationId = "task14-contact";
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
        tire.identity = "task14";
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
        tire.domain = w::ContactDomain{"Z", "1", "task14", fixture, "assumed", Range{100, 10000}, Range{0, 60}, Range{-10, 10}, Range{-200, 200}, Range{-2, 2}, Range{-.6, .6}, Range{-.3, .3}, Range{280, 350}, Range{180000, 300000}, Range{.1, .6}, Range{.1, .6}};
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

p::PowerMapDefinition powerMap(bool electric) {
    p::PowerMapDefinition m;
    m.id = electric ? "task14-edu" : "task14-ice";
    m.version = "original-assumed-1";
    m.kind = electric ? p::PowerMapKind::EduDcPower : p::PowerMapKind::IceFuelRate;
    m.sourceBytes = electric ? "original task14 SI bench:nu=[0,400];T=[0,40];Pdc=nu*T+190;350V;motor+inverter;no gear" : "original task14 SI bench:nu=[1,400];T=[0,40];fuel=.0004kg/s;350K;brake output;accessories disabled";
    m.port = {"map-shaft", "named-test-housing", "positive source-to-load axis", "relative_to_named_housing", "brake/equivalent output"};
    m.source = source(electric ? "rad/s;N*m;W" : "rad/s;N*m;kg/s", "power-map-1", "shaft-relative", "map-shaft", 3);
    m.source.sourceHash = vehicle::common::sha256(m.sourceBytes);
    m.source.sourceReference = "inline:task14-source-map-bench";
    m.source.valueRangeSI = {{electric ? 0. : 1., 400}, {0, 40}, {electric ? -20000. : 0., electric ? 20000. : .01}};
    m.speedAxisRadS = {electric ? 0. : 1., 400};
    m.torqueAxisNm = {0, 40};
    m.values = electric ? std::vector<std::optional<double>>{190., 190., 190., 16190.} : std::vector<std::optional<double>>{.0004, .0004, .0004, .0004};
    m.validCells = std::vector<bool>(1, true);
    m.positiveLimit = {m.speedAxisRadS, {40, 40}};
    if (electric) {
        m.fixedVoltageV = 350;
        m.includedLossIds = {"inverter-motor"};
    } else
        m.fixedTemperatureK = 350;
    m.efficiencyNormalization = 1;
    return m;
}
p::PowertrainDefinition powerDefinition(bool electric) {
    p::PowertrainDefinition d;
    d.id = electric ? "edu-drive" : "ice-drive";
    d.version = "assumed-affine-request-1";
    d.source = source("1");
    d.map = std::make_shared<const p::PowerMap>(powerMap(electric));
    d.transmission = {"equivalent-massless-fixed-share-1", 2, .9, {0, 0, .5, .5}, "external-fixed-gear"};
    d.requestedTorqueNm = {{0, 10}, {25, 25}};
    d.speedGainNmPerRadS = 0;
    d.referenceSpeedRadS = 40;
    d.sourceLossMultiplier = 1;
    if (electric) {
        d.voltageV = p::PortTimeCurve{{0, 10}, {350, 350}};
        d.dcBoundaryPowerW = Range{0, 20000};
    } else
        d.temperatureK = p::PortTimeCurve{{0, 10}, {350, 350}};
    d.mode = p::SourceMode::Lookup;
    d.allowDcReturn = false;
    return d;
}
std::shared_ptr<const p::StagePortSet> portSet(const p::PowertrainDefinition& d) {
    return std::make_shared<const p::StagePortSet>(std::vector<std::shared_ptr<const p::StagePortProvider>>{std::make_shared<const p::PowertrainStagePort>(d)});
}
void shaftBalance() {
    for (bool electric : {false, true}) {
        auto d = definition(false);
        const auto prescribed = std::make_unique<const p::PrototypeDynamics>(d);
        auto ports = powerDefinition(electric);
        d.stagePorts = portSet(ports);
        const auto coupled = std::make_unique<const p::PrototypeDynamics>(d);
        auto ib = initial(*prescribed, 6.4), ic = initial(*coupled, 6.4);
        *ib.v[5].value = *ic.v[5].value = .2;
        auto before = prescribed->initialize(ib), state = coupled->initialize(ic);
        auto baseline = prescribed->evaluate(before, "no-source"), stage = coupled->evaluate(state, "shaft-balance");
        const double pitchChange = -45. / (21775. / 12);
        near(stage.acceleration[5] - baseline.acceleration[5], pitchChange);
        for (std::size_t i = 0; i < 4; ++i) {
            const double torque = i < 2 ? 0. : 22.5;
            near(stage.nonconservativeForce[10 + i] - baseline.nonconservativeForce[10 + i], torque);
            near(stage.acceleration[10 + i] - baseline.acceleration[10 + i], torque / 2 - pitchChange);
        }
        require(stage.inputs.stagePorts && stage.inputs.stagePorts->shaft, "same-stage source report missing");
        const auto& report = *stage.inputs.stagePorts->shaft;
        near(report.mapSpeedRadS.value, 40);
        near(report.mapTorqueNm.value, 25);
        near(report.shaftPowerW.value, 1000);
        near(report.wheelPowerW.value, 900);
        near(report.gearLossW.value, 100);
        near(stage.ledgerPowerW[0], 900);
        double rotor = 0, housing = 0;
        for (std::size_t i = 0; i < 4; ++i) {
            rotor += report.rotorAbsolutePowerW[i];
            housing += report.carrierReactionPowerW[i];
        }
        near(rotor, 909);
        near(housing, -9);
        near(rotor + housing, 900);
        if (electric) {
            require(report.dcPowerW && report.sourceLossW, "DC/loss missing");
            near(report.dcPowerW->value, 1190);
            near(report.sourceLossW->value, 190);
        } else {
            require(report.fuelRateKgS && !report.dcPowerW, "fuel/DC distinction");
            near(report.fuelRateKgS->value, .0004);
        }
        auto trial = coupled->trial(state, 1e-6, "shaft-trial");
        require(trial.state5.y[28] > 0, "joint drive work absent");
        auto advance = coupled->advance(state, {"shaft-advance", .00001});
        require(advance.finalState.y[28] > 0, "production advance did not integrate source work");
        std::cout << "kind=" << (electric ? "EDU" : "ICE") << " shaft_W=" << report.shaftPowerW.value << " wheel_W=" << report.wheelPowerW.value << " gear_W=" << report.gearLossW.value << " rotor_W=" << rotor << " housing_W=" << housing << " pitch_delta=" << stage.acceleration[5] - baseline.acceleration[5] << " work_J=" << advance.finalState.y[28] << '\n';
    }
}
template <class Action>
void portReject(Action action, p::StagePortErrorCode code) {
    try {
        action();
    } catch (const p::StagePortError& e) {
        require(e.code() == code, e.what());
        std::cout << "typed_port=" << p::stagePortErrorName(e.code()) << " path=" << e.path() << '\n';
        return;
    }
    throw std::runtime_error("expected typed port rejection");
}
template <class Action>
f::FullError fullReject(Action action, p::StagePortErrorCode code) {
    try {
        action();
    } catch (const f::FullError& e) {
        require(e.code() == f::ErrorCode::StagePortFailure && e.stagePortCode() == code, e.what());
        std::cout << "typed_stage=" << p::stagePortErrorName(code) << " path=" << e.fieldPath() << " stage=" << e.context().stageId << '\n';
        return e;
    }
    throw std::runtime_error("expected typed mechanical port rejection");
}
p::PowerMapDefinition iceI() {
    auto m = powerMap(false);
    const double pi = std::acos(-1.);
    m.id = "ICE-I";
    m.sourceBytes = "DES035 original assumed ICE I;2speed x3torque;canonicalSI;600/1200rpm;ratekg/s";
    m.source.sourceHash = vehicle::common::sha256(m.sourceBytes);
    m.speedAxisRadS = {20 * pi, 40 * pi};
    m.torqueAxisNm = {-20, 0, 40};
    m.values = {.00015, .00020, .00060, .00025, .00030, .00110};
    m.validCells = std::vector<bool>(2, true);
    m.positiveLimit = {m.speedAxisRadS, {40, 40}};
    m.negativeLimit = p::MapEnvelope{{20 * pi, 30 * pi, 40 * pi}, {-20, -20, -20}};
    m.idleReference = std::array<double, 3>{20 * pi, 0, .0002};
    m.source.valueRangeSI = {{0, 200}, {-20, 40}, {0, .01}};
    return m;
}
p::PowerMapDefinition eduE0() {
    auto m = powerMap(true);
    m.id = "EDU-E0";
    m.sourceBytes = "DES035 original assumed E0;nu0/100;T-10/0/10;Pdc=nu*T+100;350V;includedratio9.5";
    m.source.sourceHash = vehicle::common::sha256(m.sourceBytes);
    m.speedAxisRadS = {0, 100};
    m.torqueAxisNm = {-10, 0, 10};
    m.values = {100., 100., 100., -900., 100., 1100.};
    m.validCells = std::vector<bool>(2, true);
    m.positiveLimit = {{0, 100}, {10, 10}};
    m.negativeLimit = p::MapEnvelope{{0, 50, 100}, {-10, -10, -10}};
    m.includedLossIds = {"inverter", "motor", "EDU-gearing"};
    m.includedGearRatio = 9.5;
    m.source.valueRangeSI = {{0, 100}, {-10, 10}, {-1000, 2000}};
    return m;
}
void mapOracles() {
    const double pi = std::acos(-1.);
    p::PowerMap ice(iceI());
    for (auto [nu, t, expected] : std::array<std::array<double, 3>, 4>{{{20 * pi, 0, .0002}, {40 * pi, 40, .0011}, {30 * pi, 10, .0004}, {30 * pi, -10, .000225}}})
        near(ice.evaluate({nu, t, {}, 350, p::SourceMode::Lookup}).value, expected, 1e-14);
    near(ice.evaluate({20 * pi, 0, {}, 350, p::SourceMode::IdleReference}).value, .0002, 1e-14);
    portReject([&] { ice.evaluate({30 * pi, -10, {}, 350, p::SourceMode::Dfco}); }, p::StagePortErrorCode::UnsupportedMode);
    portReject([&] { ice.evaluate({20 * pi, 0, {}, 350, p::SourceMode::DecoupledIdle}); }, p::StagePortErrorCode::MissingIdleMap);
    p::PowerMap e0(eduE0());
    auto negative = e0.evaluate({100, -10, 350, {}, p::SourceMode::Lookup});
    near(negative.value, -900);
    near(*negative.displayEfficiency, .9);
    auto zero = e0.evaluate({0, 0, 350, {}, p::SourceMode::Lookup});
    near(zero.value, 100);
    require(!zero.displayEfficiency, "zero mechanical power has no efficiency");
    near(e0.evaluate({50, 5, 350, {}, p::SourceMode::Lookup}).value, 350);
    auto d = powerMap(true);
    d.id = "EDU-E1";
    d.sourceBytes = "DES035 original assumed E1 independent polynomial;100/200rad/s;10/30Nm;1130,3190,2190,6270W";
    d.source.sourceHash = vehicle::common::sha256(d.sourceBytes);
    d.speedAxisRadS = {100, 200};
    d.torqueAxisNm = {10, 30};
    d.values = {1130., 3190., 2190., 6270.};
    d.positiveLimit = {{100, 200}, {30, 30}};
    p::PowerMap e1(d);
    auto point = e1.evaluate({125, 15, 350, {}, p::SourceMode::Lookup});
    near(point.value, 2036.25);
    near(point.value - 125 * 15, 161.25);
    require(point.gradient.has_value(), "interior map derivative missing");
    near((*point.gradient)[0], 15.65);
    near((*point.gradient)[1], 128.25);
    auto hole = iceI();
    hole.idleReference.reset();
    hole.values[4].reset();
    hole.validCells = std::vector<bool>(2, false);
    p::PowerMap edge(hole);
    near(edge.evaluate({20 * pi, 10, {}, 350, p::SourceMode::Lookup}).value, .0003, 1e-14);
    portReject([&] { edge.evaluate({30 * pi, 10, {}, 350, p::SourceMode::Lookup}); }, p::StagePortErrorCode::MissingCell);
    auto bad = d;
    bad.values[0] = 999.;
    portReject([&] { p::PowerMap rejected(bad); }, p::StagePortErrorCode::NonPassiveMap);
    bad = iceI();
    bad.source.siUnits = "rpm;N*m;g/s";
    portReject([&] { p::PowerMap rejected(bad); }, p::StagePortErrorCode::InvalidUnits);
    bad = iceI();
    bad.source.sourceHash[0] = bad.source.sourceHash[0] == '0' ? '1' : '0';
    portReject([&] { p::PowerMap rejected(bad); }, p::StagePortErrorCode::SourceIdentityMismatch);
    bad = iceI();
    std::swap(bad.torqueAxisNm[0], bad.torqueAxisNm[1]);
    portReject([&] { p::PowerMap rejected(bad); }, p::StagePortErrorCode::InvalidAxes);
    bad = iceI();
    bad.values.pop_back();
    portReject([&] { p::PowerMap rejected(bad); }, p::StagePortErrorCode::Shape);
    bad = eduE0();
    bad.efficiencyNormalization = .95;
    portReject([&] { p::PowerMap rejected(bad); }, p::StagePortErrorCode::UnsupportedNormalization);
    auto included = powerDefinition(true);
    included.map = std::make_shared<const p::PowerMap>(eduE0());
    included.transmission.ratio = 9.5;
    included.transmission.forwardEfficiency = .95;
    portReject([&] { p::PowertrainStagePort rejected(included); }, p::StagePortErrorCode::DuplicateLoss);
    std::cout << "ICE_I_mid_kg_s=.0004 negative_kg_s=.000225 E0_DC_W=-900 E1_DC_W=" << point.value << " E1_loss_W=" << point.value - 1875 << '\n';
}
void outsideMap() {
    p::PowerMap map(powerMap(true));
    near(map.evaluate({400, 40, 350, {}, p::SourceMode::Lookup}).value, 16190);
    portReject([&] { map.evaluate({std::nextafter(400., INFINITY), 40, 350, {}, p::SourceMode::Lookup}); }, p::StagePortErrorCode::OutOfMap);
    portReject([&] { map.evaluate({40, std::nextafter(40., INFINITY), 350, {}, p::SourceMode::Lookup}); }, p::StagePortErrorCode::OutOfMap);
    portReject([&] { map.evaluate({40, 25, {}, {}, p::SourceMode::Lookup}); }, p::StagePortErrorCode::UnknownVoltage);
    portReject([&] { map.evaluate({40, 25, 351, {}, p::SourceMode::Lookup}); }, p::StagePortErrorCode::ConditionMismatch);
    portReject([&] { map.evaluate({40, -1, 350, {}, p::SourceMode::Lookup}); }, p::StagePortErrorCode::MissingNegativeTorqueMap);
    auto law = powerDefinition(true);
    law.voltageV.reset();
    portReject([&] { p::PowertrainStagePort rejected(law); }, p::StagePortErrorCode::UnknownVoltage);
    law = powerDefinition(true);
    law.map = std::make_shared<const p::PowerMap>(eduE0());
    law.transmission = {"equivalent-massless-fixed-share-1", 9.5, 1, {0, 0, .5, .5}, {}};
    law.requestedTorqueNm.values = {-10, -10};
    law.dcBoundaryPowerW = Range{-20000, 20000};
    auto d = definition(false);
    d.stagePorts = portSet(law);
    auto noSink = std::make_unique<const p::PrototypeDynamics>(d);
    fullReject([&] { noSink->initialize(initial(*noSink, 3.2)); }, p::StagePortErrorCode::UnsupportedRegeneration);
    law.allowDcReturn = true;
    d.stagePorts = portSet(law);
    auto bench = std::make_unique<const p::PrototypeDynamics>(d);
    auto b = bench->initialize(initial(*bench, 3.2));
    auto out = bench->evaluate(b, "dc-bench");
    near(out.inputs.stagePorts->shaft->dcPowerW->value, -850);
    require(!out.inputs.stagePorts->shaft->batteryRegenerationSupported, "DC bench is not a battery");
    law = powerDefinition(true);
    law.voltageV = p::PortTimeCurve{{0, 1e-5, .002, 10}, {350, 350, 351, 351}};
    d = definition(false);
    d.solver->initialInternalStepS = 1e-6;
    d.stagePorts = portSet(law);
    auto late = std::make_unique<const p::PrototypeDynamics>(d);
    auto state = late->initialize(initial(*late, 6.4));
    const auto before = state;
    auto prefix = std::unique_ptr<f::FullTrial>(new f::FullTrial(late->trial(state, 1e-6, "legal-source-prefix")));
    require(prefix->state5.y[28] > 0, "source work did not change privately");
    for (unsigned repeat = 0; repeat < 3; ++repeat) {
        auto err = fullReject([&] { late->advance(state, {"late-voltage", .002}); }, p::StagePortErrorCode::ConditionMismatch);
        require(err.context().uncommittedAcceptedInternalSteps > 0 && err.context().uncommittedCandidateTimeS > 0, "source failure was not late");
        require(state == before, "late source failure leaked full state/work/anchor");
        std::cout << "late_source_repeat=" << repeat << " accepted_private=" << err.context().uncommittedAcceptedInternalSteps << " private_t=" << *err.context().uncommittedCandidateTimeS << " prefix_work_J=" << prefix->state5.y[28] << " all_state_equal=true\n";
    }
    auto good = definition(false);
    good.stagePorts = portSet(powerDefinition(true));
    auto clean = std::make_unique<const p::PrototypeDynamics>(good);
    auto fresh = clean->initialize(initial(*clean, 6.4));
    auto a = clean->advance(fresh, {"clean", .002}), c = clean->advance(fresh, {"clean", .002});
    require(a.finalState == c.finalState, "clean restart not reproducible");
}
class LinearWrench final : public p::StagePortProvider {
  public:
    explicit LinearWrench(bool stale = false)
        : stale_(stale) {
        auto meta = source("N;N*m", "full-1", "B", "S", 6);
        meta.sourceHash = vehicle::common::sha256("Fx[N]=100+2[N/m]*XG+3[N*s/m]*vX+5[N/s]*t;M=0;bodyS");
        descriptor_ = {"analytic-wrench", "assumed-1", p::StagePortRole::BodyWrench, meta, {0, 10}, {}, {}, Vector3{.4, .2, 71. / 120}, "S", {}};
        p::PortEncoding e;
        e.text("analytic-wrench-1");
        for (double x : {100., 2., 3., 5.})
            e.number(x);
        e.number(stale);
        bytes_ = e.bytes;
    }
    const p::StagePortDescriptor& descriptor() const noexcept override { return descriptor_; }
    const std::string& canonicalBytes() const noexcept override { return bytes_; }
    std::unique_ptr<const p::StagePortProvider> frozenCopy() const override { return std::make_unique<const LinearWrench>(*this); }
    p::StagePortContribution evaluate(const p::StagePortInput& in) const override {
        p::StagePortContribution r;
        r.configurationSha256 = in.configurationSha256;
        r.stageId = stale_ ? "stale" : in.stageId;
        r.timeS = in.timeS;
        r.forceB[0].value = 100 + 2 * in.mechanical[0] + 3 * in.mechanical[14] + 5 * in.timeS;
        r.forceB[0].stateGradient[0] = 2;
        r.forceB[0].stateGradient[14] = 3;
        r.forceB[0].timeDerivative = 5;
        return r;
    }

  private:
    p::StagePortDescriptor descriptor_;
    std::string bytes_;
    bool stale_;
};
f::FullDefinition wrenchDefinition(bool stale = false) {
    auto d = definition(false);
    d.program->aero.mode = f::AeroMode::PrescribedBodyFixedWrench;
    d.program->aero.referencePointId = "S";
    d.program->aero.pointB = parameter(Vector3{.4, .2, 71. / 120}, "m", "B", "S");
    for (auto& v : d.program->aero.forceB)
        v = constant();
    for (auto& v : d.program->aero.momentAtPointBNm)
        v = constant();
    bindProgram(d);
    d.stagePorts = std::make_shared<const p::StagePortSet>(std::vector<std::shared_ptr<const p::StagePortProvider>>{std::make_shared<const LinearWrench>(stale)});
    return d;
}
void stageDerivatives() {
    auto d = definition(false), plain = d;
    auto law = powerDefinition(true);
    law.speedGainNmPerRadS = -.1;
    law.requestedTorqueNm.values = {25, 1025};
    d.stagePorts = portSet(law);
    auto model = std::make_unique<const p::PrototypeDynamics>(d);
    auto base = std::make_unique<const p::PrototypeDynamics>(plain);
    auto s = model->initialize(initial(*model, 6.4)), b = base->initialize(initial(*base, 6.4));
    auto e = model->evaluate(s, "derivative"), z = base->evaluate(b, "baseline");
    const double pitchGrad = .18 / (21775. / 12);
    near(e.mechanicalJacobian[19 * 28 + 26] - z.mechanicalJacobian[19 * 28 + 26], pitchGrad);
    near(e.mechanicalJacobian[26 * 28 + 26] - z.mechanicalJacobian[26 * 28 + 26], -.045 - pitchGrad);
    near(e.stagePortTimeDerivative[19], -180 / (21775. / 12));
    near(e.stagePortTimeDerivative[26], 45 + 180 / (21775. / 12));
    for (auto col : {std::size_t(0), std::size_t(5), std::size_t(14), std::size_t(19), std::size_t(26)}) {
        auto plus = s, minus = s;
        double h = 1e-6;
        plus.y[col] += h;
        minus.y[col] -= h;
        auto ep = model->evaluate(plus, "fd+"), em = model->evaluate(minus, "fd-");
        for (std::size_t row = 14; row < 28; ++row)
            near(e.mechanicalJacobian[row * 28 + col], (ep.rhs[row] - em.rhs[row]) / (2 * h), 1e-5);
    }
    auto timed = powerDefinition(true);
    timed.requestedTorqueNm.values = {25, 10000025};
    auto td = definition(false);
    td.stagePorts = portSet(timed);
    auto fast = std::make_unique<const p::PrototypeDynamics>(td);
    auto f = fast->evaluate(fast->initialize(initial(*fast, 6.4)), "time-rate");
    require(f.RfastPerS > 4500, "explicit source time derivative omitted from rate bound");
    auto wd = wrenchDefinition();
    auto wm = std::make_unique<const p::PrototypeDynamics>(wd);
    auto ws = wm->initialize(initial(*wm, 6.4));
    auto w = wm->evaluate(ws, "wrench");
    near(w.mechanicalJacobian[14 * 28 + 0], 2. / 1400);
    near(w.mechanicalJacobian[14 * 28 + 14] - z.mechanicalJacobian[14 * 28 + 14], 3. / 1400);
    near(w.stagePortTimeDerivative[14], 5. / 1400);
    near(w.ledgerPowerW[1], (100 + .8 + 3 * 6.4) * 6.4);
    auto trial = std::unique_ptr<f::FullTrial>(new f::FullTrial(model->trial(s, 1e-6, "fresh-stages")));
    constexpr std::array<double, 7> nodes{0, .2, .3, .8, 8. / 9, 1, 1};
    for (std::size_t i = 0; i < 7; ++i) {
        auto& st = trial->stages[i];
        const auto& p = *st.inputs.stagePorts;
        near(st.timeS, 1e-6 * nodes[i]);
        require(p.stageId == st.stageId && p.timeS == st.timeS && p.configurationSha256 == model->configurationSha256(), "stale source stage identity");
        near(p.shaft->mapTorqueNm.value, 25 + 100 * nodes[i] * 1e-6 - .1 * (p.shaft->mapSpeedRadS.value - 40));
    }
    std::cout << "source_J_pitch=" << e.mechanicalJacobian[19 * 28 + 26] - z.mechanicalJacobian[19 * 28 + 26] << " source_time_pitch=" << e.stagePortTimeDerivative[19] << " time_Rfast=" << f.RfastPerS << " wrench_Jx=" << w.mechanicalJacobian[14 * 28 + 0] << " fresh_stage_count=7\n";
}
void ownershipAtomicity() {
    auto law = powerDefinition(true);
    auto provider = std::make_shared<const p::PowertrainStagePort>(law);
    auto d = definition(false);
    d.stagePorts = portSet(law);
    auto frozen = std::make_unique<const p::PrototypeDynamics>(d);
    auto state = frozen->initialize(initial(*frozen, 6.4));
    auto oldHash = frozen->configurationSha256();
    law.transmission.ratio = 3;
    law.requestedTorqueNm.values = {30, 30};
    auto old = frozen->evaluate(state, "frozen");
    near(old.inputs.stagePorts->shaft->mapTorqueNm.value, 25);
    require(frozen->configurationSha256() == oldHash, "provider borrowed mutable definition");
    auto changed = definition(false);
    changed.stagePorts = portSet(law);
    require(std::make_unique<const p::PrototypeDynamics>(changed)->configurationSha256() != oldHash, "provider data absent from canonical identity");
    d = definition(false);
    d.program->wheels[2].driveTorqueNm = constant(1);
    bindProgram(d);
    d.stagePorts = portSet(powerDefinition(true));
    try {
        auto duplicate = std::make_unique<const p::PrototypeDynamics>(d);
        throw std::runtime_error("duplicate drive accepted");
    } catch (const f::FullError& e) {
        require(e.code() == f::ErrorCode::OwnershipViolation, "wrong drive ownership error");
    }
    portReject([&] { p::StagePortSet duplicate({provider, provider}); }, p::StagePortErrorCode::OwnershipViolation);
    portReject([&] { provider->requireChemicalClosure(); }, p::StagePortErrorCode::UnsupportedChemicalClosure);
    auto bad = wrenchDefinition(true);
    auto stale = std::make_unique<const p::PrototypeDynamics>(bad);
    fullReject([&] { stale->initialize(initial(*stale, 6.4)); }, p::StagePortErrorCode::StageIdentityMismatch);
    d = definition(false);
    d.solver->initialInternalStepS = 1e-6;
    d.solver->maxTrials = 1;
    d.stagePorts = portSet(powerDefinition(true));
    auto bounded = std::make_unique<const p::PrototypeDynamics>(d);
    auto accepted = bounded->initialize(initial(*bounded, 6.4));
    auto before = accepted;
    auto prefix = std::unique_ptr<f::FullTrial>(new f::FullTrial(bounded->trial(accepted, 1e-6, "budget-prefix")));
    require(prefix->state5.y[28] > 0, "prefix unchanged");
    try {
        bounded->advance(accepted, {"late-budget", .002});
        throw std::runtime_error("source budget accepted");
    } catch (const f::FullError& e) {
        require(e.code() == f::ErrorCode::StepExhausted && e.context().uncommittedAcceptedInternalSteps == 1 && accepted == before, "source budget rollback failed");
    }
    std::cout << "source_copy_immutable=true duplicate_owners_rejected=true stale_stage_rejected=true prefix_work_J=" << prefix->state5.y[28] << " rollback_all_state_equal=true\n";
}

struct RefineLevel {
    std::vector<std::array<double, 38>> samples;
    unsigned accepted{};
    double maxH{};
    double maxNormalizedResidual{};
};
RefineLevel refineLevel(unsigned divisor) {
    auto d = definition(false);
    d.stagePorts = portSet(powerDefinition(true));
    d.solver->resolutionDivisor = divisor;
    d.solver->initialInternalStepS = d.solver->maxInternalStepS = .004 / divisor;
    const p::PrototypeDynamics model(d);
    auto state = model.initialize(initial(model, 6.4));
    RefineLevel level;
    for (unsigned sample = 0; sample <= 500; ++sample) {
        auto stage = model.evaluate(state, "integration-sample");
        const double scale = std::max({1., state.excitationScaleJ, state.y[37]});
        level.maxNormalizedResidual = std::max(level.maxNormalizedResidual, std::abs(stage.energyResidualJ) / scale);
        level.samples.push_back(state.y);
        if (sample == 500)
            break;
        const auto advance = model.advance(state, {"integration-" + std::to_string(divisor), .02 * (sample + 1)});
        require(advance.outcome == f::Outcome::TargetReached, "10s source advance stopped before the frozen horizon");
        state = advance.finalState;
        level.accepted += advance.acceptedInternalSteps;
        level.maxH = std::max(level.maxH, advance.maxInternalStepS);
    }
    require(state.timeS == 10, "horizon is not the preregistered 10s");
    require(level.maxNormalizedResidual <= .001, "10s source mechanical budget exceeds 0.1 percent");
    return level;
}

void prescribedRetention() {
    auto plain = definition(false);
    const auto prescribed = std::make_unique<const p::PrototypeDynamics>(plain);
    auto state = prescribed->initialize(initial(*prescribed, 6.4));
    auto stage = prescribed->evaluate(state, "prescribed-only");
    require(!stage.inputs.stagePorts, "absent provider must not invent a stage port");
    near(stage.ledgerPowerW[0], 0);
    const auto hash = prescribed->configurationSha256();
    auto advanced = prescribed->advance(state, {"prescribed-retention", .001}).finalState;
    require(prescribed->configurationSha256() == hash, "prescribed identity changed during advance");
    require(advanced.y[28] == 0, "prescribed path absorbed source work");
    auto ports = powerDefinition(true);
    auto coupledDef = plain;
    coupledDef.stagePorts = portSet(ports);
    const auto coupled = std::make_unique<const p::PrototypeDynamics>(coupledDef);
    require(coupled->configurationSha256() != hash, "optional source omitted from identity");
    auto sourced = coupled->evaluate(coupled->initialize(initial(*coupled, 6.4)), "source-present");
    require(sourced.inputs.stagePorts && sourced.inputs.stagePorts->shaft, "source report missing");
    const auto& report = *sourced.inputs.stagePorts->shaft;
    near(report.wheelPowerW.value, 900);
    near(sourced.ledgerPowerW[0], 900);
    require(report.dcPowerW && report.dcPowerW->value != report.wheelPowerW.value, "wheel work aliased to DC power");
    near(report.dcPowerW->value, 1190);
    std::cout << "prescribed_hash_retained=true source_work_when_absent=0 wheel_W=900 dc_W=" << report.dcPowerW->value << " distinct=true\n";
}
void integrationRefinement() {
    auto d = definition(false);
    d.stagePorts = portSet(powerDefinition(true));
    const p::PrototypeDynamics replay(d);
    const auto origin = replay.initialize(initial(replay, 6.4));
    const auto first = replay.advance(origin, {"same-environment-replay", .02}).finalState;
    const auto second = replay.advance(origin, {"same-environment-replay", .02}).finalState;
    for (std::size_t i = 0; i < 38; ++i)
        near(first.y[i], second.y[i]);
    std::array<RefineLevel, 3> levels{refineLevel(1), refineLevel(2), refineLevel(4)};
    require(levels[0].accepted < levels[1].accepted && levels[1].accepted < levels[2].accepted, "accepted steps did not refine");
    require(levels[0].maxH > levels[1].maxH && levels[1].maxH > levels[2].maxH, "actual max step did not refine");
    double coarseDifference = 0, fineDifference = 0;
    require(levels[0].samples.size() == 501 && levels[1].samples.size() == 501 && levels[2].samples.size() == 501, "sample grid mismatch");
    for (std::size_t sample = 0; sample < levels[2].samples.size(); ++sample) {
        for (std::size_t j = 0; j < 38; ++j) {
            const double a = levels[0].samples[sample][j], b = levels[1].samples[sample][j], c = levels[2].samples[sample][j];
            coarseDifference = std::max(coarseDifference, std::abs(a - b) / std::max(1., std::abs(b)));
            fineDifference = std::max(fineDifference, std::abs(b - c) / std::max(1., std::abs(c)));
        }
    }
    require(fineDifference <= .01, "last two resolutions exceed 1 percent");
    std::cout << std::setprecision(17)
              << "integration_refinement duration_s=10 kind=EDU assumed_engineering_only=true"
              << " accepted=" << levels[0].accepted << ',' << levels[1].accepted << ',' << levels[2].accepted
              << " max_h=" << levels[0].maxH << ',' << levels[1].maxH << ',' << levels[2].maxH
              << " budget=" << levels[0].maxNormalizedResidual << ',' << levels[1].maxNormalizedResidual << ',' << levels[2].maxNormalizedResidual
              << " coarse_difference=" << coarseDifference
              << " fine_difference=" << fineDifference
              << " replay_equal=true threshold_budget=.001 threshold_refinement=.01\n";
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    std::cout << std::setprecision(17);
    try {
        if (std::string(argv[1]) == "shaft_balance")
            shaftBalance();
        else if (std::string(argv[1]) == "map_oracles")
            mapOracles();
        else if (std::string(argv[1]) == "outside_map")
            outsideMap();
        else if (std::string(argv[1]) == "stage_derivatives")
            stageDerivatives();
        else if (std::string(argv[1]) == "ownership_atomicity")
            ownershipAtomicity();
        else if (std::string(argv[1]) == "integration_refinement")
            integrationRefinement();
        else if (std::string(argv[1]) == "prescribed_retention")
            prescribedRetention();
        else
            return 2;
        std::cout << "prototype_powertrain." << argv[1] << " PASS assumed_engineering_only=true\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
