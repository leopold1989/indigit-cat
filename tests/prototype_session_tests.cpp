#include "prototype_import.hpp"
#include "prototype_session_fixture.hpp"
// allow: SIZE_OK - original assumed joint fixture data plus the three required acceptance selectors.
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/prototype_powertrain.hpp"
#include "vehicle/prototype_recording.hpp"
#include <cmath>
#include <fstream>
#include <iostream>
#include <sstream>

namespace prototype_session_test {
namespace app = vehicle::app;
namespace c = vehicle::component;
namespace f = vehicle::component_suspension;
namespace p = vehicle::prototype;
namespace w = vehicle::wheel_contact;
namespace fs = std::filesystem;
using c::Range;
constexpr const char* fixtureIdentity = "assumed-definition-ev";
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected, double tolerance = 1e-12) {
    if (!std::isfinite(actual) || std::abs(actual - expected) > tolerance * std::max(1., std::abs(expected))) {
        std::ostringstream message;
        message.precision(17);
        message << "numeric mismatch actual=" << actual << " expected=" << expected << " tolerance=" << tolerance;
        throw std::runtime_error(message.str());
    }
}
struct Site {
    const char* frame = "B";
    const char* point = "quantity_definition";
    const char* domain = "full-1";
};
c::SourceRecord source(std::string unit, Site site = {}, std::size_t count = 1) {
    c::SourceRecord s;
    s.source = c::Source::Assumed;
    s.sourceReference = "inline:original-task18-session-fixture";
    s.sourceHash = vehicle::common::sha256("task18 assumed application fixture; no vehicle calibration");
    s.applicableIdentity = fixtureIdentity;
    s.sourceVersion = "1";
    s.originalUnits = s.siUnits = std::move(unit);
    s.conversionReference = "identity SI";
    s.frame = site.frame;
    s.referencePoint = site.point;
    s.quantityDefinition = "original assumed application fixture";
    s.extractionDate = "2026-11-11";
    s.licenseStatus = "original assumption";
    s.uncertainty = "missing";
    s.domainReference = site.domain;
    s.valueRangeSI.assign(count, {-1e8, 1e8});
    return s;
}
template <class T>
c::Parameter<T> parameter(T value, std::string unit, Site site = {}) {
    const auto count = [&] { if constexpr (std::is_same_v<T, double>) return std::size_t(1); else return value.size(); }();
    return {value, source(std::move(unit), site, count)};
}
f::TimeFunction constant(double value = 0) {
    f::TimeFunction result;
    result.kind = f::FunctionKind::Constant;
    result.constant = value;
    return result;
}
p::PrototypeDefinition declaration() {
    const auto path = fs::path(VEHICLE_PROTOTYPE_DATA) / "definition-ev.json";
    auto input = vehicle::prototype_io::importDefinition(vehicle::common::readFileBounded(path, vehicle::common::metadataByteLimit)).input();
    for (auto& wheel : input.assembly.wheels) {
        const Site site{"body", "O_body", "definition-math/1"};
        wheel.spinInertiaKgM2.value = 2;
        wheel.rotor = p::RotorPartition{parameter(45., "kg", site), parameter(1., "kg*m^2", site)};
    }
    return p::PrototypeDefinition(std::move(input));
}
void attachPowertrain(f::FullDefinition& d) {
    p::PowerMapDefinition map;
    map.id = "task18-edu";
    map.version = "assumed-1";
    map.kind = p::PowerMapKind::EduDcPower;
    map.source = source("rad/s;N*m;W", {"shaft-relative", "map-shaft", "power-map-1"}, 3);
    map.source.valueRangeSI = {{0, 400}, {0, 40}, {-20000, 20000}};
    map.sourceBytes = "task18 assumed DC map P=nu*T+190";
    map.source.sourceHash = vehicle::common::sha256(map.sourceBytes);
    map.source.sourceReference = "inline:task18-assumed-dc-map";
    map.port = {"map-shaft", "housing", "positive source-to-load", "relative_to_named_housing", "brake output"};
    map.speedAxisRadS = {0, 400};
    map.torqueAxisNm = {0, 40};
    map.values = {190., 190., 190., 16190.};
    map.validCells = {true};
    map.positiveLimit = {map.speedAxisRadS, {40, 40}};
    map.fixedVoltageV = 350;
    map.includedLossIds = {"inverter-motor"};
    map.efficiencyNormalization = 1;
    p::PowertrainDefinition power;
    power.id = "task18-drive";
    power.version = "assumed-1";
    power.source = source("1");
    power.map = std::make_shared<const p::PowerMap>(map);
    power.transmission = {"equivalent-massless-fixed-share-1", 2, .9, {0, 0, .5, .5}, "external-gear"};
    power.requestedTorqueNm = {{0, 1}, {25, 25}};
    power.speedGainNmPerRadS = 0;
    power.referenceSpeedRadS = 40;
    power.sourceLossMultiplier = 1;
    power.voltageV = p::PortTimeCurve{{0, 1}, {350, 350}};
    power.dcBoundaryPowerW = Range{0, 20000};
    power.mode = p::SourceMode::Lookup;
    power.allowDcReturn = false;
    d.stagePorts = std::make_shared<const p::StagePortSet>(std::vector<std::shared_ptr<const p::StagePortProvider>>{std::make_shared<const p::PowertrainStagePort>(power)});
}
f::FullDefinition mechanical(const p::PrototypeAssembly& assembly) {
    f::FullDefinition d;
    d.schema = p::dynamicsSchema;
    d.configurationId = "task18-mechanical";
    d.kinematicsContract = p::dynamicsKinematics;
    d.massContract = p::dynamicsMass;
    d.suspensionContract = f::suspensionContract;
    d.rotorContract = f::rotorContract;
    d.otherMechanicalLosses = "explicitly-disabled-1";
    d.kinematicsSource = d.massSource = d.suspensionSource = d.rotorSource = source("1");
    d.gravityMps2 = parameter(9.80665, "m/s^2", {"W"});
    d.crossPreloadN = parameter(0., "N");
    d.ownership = {"state_radial", "wheel_center_carrier_spin_projection", "eliminated_audit_only", "absent", "disabled"};
    w::ContactDefinition contact;
    contact.schema = w::configSchema;
    contact.configurationId = "task18-contact";
    contact.assembly = assembly;
    contact.lowSpeedContract = w::lowSpeedContract;
    contact.kinematicsContract = w::kinematicsContract;
    contact.radiusWrenchContract = w::radiusWrenchContract;
    contact.vEpsilonMps = {.5, source("m/s", {"C", "contact_reference_line", "contact-contract/1"})};
    contact.kinematicsSource = contact.radiusClosureSource = source("1", {"B", "quantity_definition", "contact-contract/1"});
    const std::string zeros = "PDX2 PDX3 PEX1 PEX2 PEX3 PEX4 PKX2 PKX3 PHX1 PHX2 PVX1 PVX2 RBX2 RBX3 REX1 REX2 RHX1 PTX1 PTX2 PTX3 PDY2 PDY3 PEY1 PEY2 PEY3 PEY4 PKY3 PHY1 PHY2 PHY3 PVY1 PVY2 PVY3 PVY4 RBY2 RBY3 REY1 REY2 RHY1 RHY2 RVY1 RVY2 RVY3 RVY4 RVY5 RVY6 PTY1 PTY2 PEY5 PKY5 PKY6 PKY7 PPY1 PPY2 PPY3 PPY4 PPY5 RBY4";
    const std::string ones = "PCX1 PDX1 PKX1 RBX1 RCX1 PCY1 PDY1 PKY2 RBY1 RCY1 LFZO LCX LMUX LEX LKX LHX LVX LGAX LCY LMUY LEY LKY LKYG LHY LVY LGAY LTR LRES LGAZ LXAL LYKA LVYKA LS LSGKP LSGAL LGYR LMX LVMX LMY";
    for (std::size_t i = 0; i < 4; ++i) {
        w::TireDefinition tire;
        tire.wheelId = static_cast<c::WheelId>(i);
        tire.identity = fixtureIdentity;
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
        tire.source = source(std::string(w::coefficientConvention), {"C", "P", "Z/1"}, 100);
        tire.domain = w::ContactDomain{"Z", "1", fixtureIdentity, "task18 assumed tires", "assumed", Range{100, 10000}, Range{0, 60}, Range{-10, 10}, Range{-200, 200}, Range{-2, 2}, Range{-.6, .6}, Range{-.3, .3}, Range{280, 350}, Range{180000, 300000}, Range{.1, .6}, Range{.1, .6}};
        contact.wheels[i] = tire;
        auto& wheel = d.wheels[i];
        wheel.wheelId = static_cast<c::WheelId>(i);
        wheel.springRateNpm = parameter(40000., "N/m");
        wheel.damperNspm = parameter(2000., "N*s/m");
        wheel.radialRateNpm = parameter(200000., "N/m");
        wheel.radialDamperNspm = parameter(0., "N*s/m");
        wheel.installationLengthM = parameter(.5, "m");
        wheel.rotorMassKg = parameter(45., "kg");
        wheel.rotorTransverseInertiaKgM2 = parameter(1., "kg*m^2");
        wheel.temperatureK = parameter(300., "K");
        wheel.pressurePa = parameter(240000., "Pa");
    }
    d.contact = std::move(contact);
    f::FullDomain domain;
    domain.version = "full-1";
    domain.source = source("1", {"B/W"});
    domain.timeS = Range{0, 1};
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
    d.domain = std::move(domain);
    f::FullDP54Settings solver;
    solver.integratorContract = f::integratorContract;
    solver.source = source("1", {"B/W"});
    solver.relativeTolerance = 1e-9;
    solver.positionAbsoluteToleranceM = solver.angleAbsoluteToleranceRad = 1e-12;
    solver.linearVelocityAbsoluteToleranceMps = solver.angularVelocityAbsoluteToleranceRadS = 1e-10;
    solver.workAbsoluteToleranceJ = 1e-9;
    solver.initialInternalStepS = solver.maxInternalStepS = .001;
    solver.safetyFactor = .9;
    solver.minimumFactor = .1;
    solver.maximumFactor = 2;
    solver.maxTrials = 256;
    solver.maxConsecutiveRejected = 12;
    solver.resolutionDivisor = 1;
    solver.rateTimeScaleS = solver.rateCoordinateScaleM = solver.rateCoordinateScaleRad = 1;
    solver.rateLinearVelocityScaleMps = solver.rateAngularVelocityScaleRadS = 100;
    solver.eventSpinToleranceRadS = 1e-8;
    solver.eventTimeToleranceS = 1e-10;
    solver.eventMaxIterations = 64;
    solver.scratchLimitBytes = 8388608;
    solver.trialLimitBytes = 2097152;
    d.solver = std::move(solver);
    f::FullProgram program;
    program.version = f::programContract;
    program.source = source("1", {"B/W"});
    program.timeS = Range{0, 1};
    program.aero.mode = f::AeroMode::Disabled;
    program.quantitySources["timeS.lo"] = program.quantitySources["timeS.hi"] = source("s", {"W"});
    for (std::size_t i = 0; i < 4; ++i) {
        auto& wheel = program.wheels[i];
        wheel.steerRad = wheel.driveTorqueNm = wheel.brakeMagnitudeNm = wheel.roadHeightM = constant();
        wheel.roadTangentVelocityWorldMps = {constant(), constant()};
        const auto prefix = "wheels[" + std::to_string(i) + "].";
        for (const auto& [name, unit, frame, point] : {std::tuple{"steerRad", "rad", "B", "quantity_definition"}, std::tuple{"driveTorqueNm", "N*m", "B", "quantity_definition"}, std::tuple{"brakeMagnitudeNm", "N*m", "B", "quantity_definition"}, std::tuple{"roadHeightM", "m", "W", "quantity_definition"}})
            program.quantitySources[prefix + name + ".constant"] = source(unit, {frame, point});
        for (std::size_t j = 0; j < 2; ++j)
            program.quantitySources[prefix + "roadTangentVelocityWorldMps[" + std::to_string(j) + "].constant"] = source("m/s", {"W", "quantity_definition"});
    }
    d.program = std::move(program);
    attachPowertrain(d);
    return d;
}
f::FullInitial initial(const p::PrototypeAssembly& assembly) {
    f::FullInitial s;
    s.mode = f::InitialMode::CheckedDynamic;
    const Site site{"W", "initial_state"};
    s.timeS = parameter(0., "s", site);
    s.excitationScaleJ = parameter(1., "J", site);
    for (std::size_t i = 0; i < 14; ++i) {
        const bool length = i < 2 || i == 3 || (i >= 6 && i < 10);
        double q = 0, v = i == 0 ? 6.4 : 0;
        if (i < 2)
            q = assembly.total().cgM[i];
        if (i == 3)
            q = assembly.groups()[0].cgM[2];
        if (i >= 6 && i < 10)
            q = assembly.groups()[i - 5].cgM[2];
        if (i == 5)
            v = .2;
        if (i >= 10)
            v = 20;
        s.q[i] = parameter(q, length ? "m" : "rad", site);
        s.v[i] = parameter(v, length ? "m/s" : "rad/s", site);
    }
    return s;
}
app::PrototypeSessionDefinition definition() {
    const auto frozen = declaration();
    app::PrototypeSessionDefinition d{frozen};
    d.mechanical = mechanical(frozen.assembly());
    d.initial = initial(frozen.assembly());
    d.stepS = .001;
    d.endTimeS = .003;
    p::BatteryDefinition battery;
    battery.id = "task18-battery";
    battery.version = "assumed-1";
    battery.source = source("SI", {"B", "battery_port", "assumed-battery/1"});
    battery.capacityC = 10000;
    battery.openCircuitVoltageV = {{.2, .8}, {120, 120}};
    battery.resistanceSoc = {.2, .8};
    battery.resistanceTemperatureK = {273.15, 333.15};
    battery.resistanceOhm = {.1, .1, .1, .1};
    battery.soc = {.2, .8};
    battery.temperatureK = {273.15, 333.15};
    battery.terminalVoltageV = {50, 150};
    battery.dischargeCurrentA = {0, 2000};
    battery.chargeCurrentA = {0, 100};
    battery.dischargePowerW = {0, 50000};
    battery.chargeAcceptancePowerW = {0, 5000};
    battery.socReference = .5;
    d.battery = std::move(battery);
    d.electricalInitial.soc = .5;
    d.batteryTemperatureK = 300;
    p::ThermalDefinition thermal;
    thermal.id = "task18-thermal";
    thermal.version = "assumed-1";
    thermal.source = source("SI", {"B", "thermal_node", "assumed-thermal/1"});
    thermal.timeS = {0, 1};
    thermal.heatCapacityJPerK = 1000;
    thermal.heatTransferCoefficientWPerK = 50;
    thermal.boundaryTemperatureK = 300;
    thermal.continuousTemperatureK = 310;
    thermal.temperatureK = {250, 500};
    thermal.peakPowerW = 1000;
    d.thermal = std::move(thermal);
    d.thermalInitial.temperatureK = 300;
    return d;
}
void finish(app::PrototypeInteractiveSession& session) {
    session.start();
    while (session.state().phase != app::PrototypeSessionPhase::Completed)
        session.step();
    session.complete();
}
template <class F>
void rejects(F action, std::optional<app::PrototypeSessionErrorCode> code = std::nullopt) {
    try {
        action();
    } catch (const app::PrototypeSessionError& error) {
        require(!code || error.code() == *code, "wrong session error code");
        return;
    } catch (const std::exception&) {
        require(!code, "wrong untyped session error");
        return;
    }
    throw std::runtime_error("expected explicit rejection");
}
fs::path scratch(const std::string& name) {
    auto directory = fs::temp_directory_path() / ("vehicle-prototype-session-" + name);
    fs::remove_all(directory);
    fs::create_directories(directory);
    return directory;
}
std::string read(const fs::path& path) {
    return vehicle::common::readFileBounded(path, vehicle::common::tableByteLimit);
}
void runReplay() {
    const auto frozen = definition();
    app::PrototypeInteractiveSession first(app::preparePrototype(frozen), 4), second(app::preparePrototype(frozen), 4);
    finish(first);
    finish(second);
    require(first.state().recordingComplete && second.state().recordingComplete, "run did not complete");
    require(*first.state().snapshot == *second.state().snapshot, "replayed state differs");
    require(first.journal().bytes() == second.journal().bytes() && first.journal().manifest() == second.journal().manifest(),
            "replayed scientific record differs");
    require(first.state().snapshot->acceptedSteps() == 3 && first.state().recordedSamples == 4, "accepted journal count");
    near(first.state().snapshot->electrical().soc, .499997, 1e-8);
    near(first.state().snapshot->thermal().temperatureK, 300 + 6 * (1 - std::exp(-.00015)), 1e-8);
    require(first.state().snapshot->workJ()[0] > 0, "mechanical work did not commit");
    const auto manifest = vehicle::dynamic_io::parse(first.journal().manifest());
    require(manifest.at("accepted_steps").array.size() == 3 && manifest.at("csv_rows").uint64() == 4, "manifest omitted accepted steps");
    require(manifest.at("configuration_sha256").str() == first.identity().canonicalSha256 &&
                manifest.at("capability_sha256").str() == first.identity().capabilitySha256 &&
                manifest.at("source_sha256").str() == first.identity().sourceSha256 &&
                manifest.at("scientific_acceptance").str() == "EXCLUDED",
            "manifest identity/science binding");
    for (std::size_t i = 1; i < first.journal().samples().size(); ++i)
        require(manifest.at("accepted_steps").array[i - 1].at("snapshot_sha256").str() == first.journal().samples()[i]->sha256(),
                "manifest step hash mismatch");
}
void cancelAtomic() {
    app::PrototypeInteractiveSession session(app::preparePrototype(definition()), 4, [](std::uint64_t generation) {
        if (generation == 2)
            throw std::runtime_error("injected journal write failure");
    });
    session.start();
    session.pause();
    session.pause();
    session.step();
    const auto stale = session.evaluateStep(session.stepToken());
    session.reset();
    session.reset();
    require(session.state().snapshot->acceptedSteps() == 0 && session.state().recordedSamples == 1, "reset retained a half step");
    session.step();
    const auto newer = session.state().snapshot;
    rejects([&] { session.commitStep(stale); }, app::PrototypeSessionErrorCode::StaleSnapshot);
    require(*session.state().snapshot == *newer && session.state().recordedSamples == 2, "stale worker overwrote newer session");
    session.cancel();
    session.cancel();
    rejects([&] { session.commitStep(stale); }, app::PrototypeSessionErrorCode::StaleSnapshot);
    require(session.state().phase == app::PrototypeSessionPhase::Cancelled && *session.state().snapshot == *newer,
            "cancel changed accepted state");
    session.reset();
    session.start();
    session.pause();
    session.step();
    const auto before = session.state();
    rejects([&] { session.step(); }, app::PrototypeSessionErrorCode::RecordingFailure);
    const auto after = session.state();
    require(after.phase == app::PrototypeSessionPhase::Failed && after.recordingFailed && !after.recordingComplete,
            "journal failure did not fail explicitly");
    require(*after.snapshot == *before.snapshot && after.lastRecorded->sha256() == before.snapshot->sha256() &&
                after.recordedSamples == before.recordedSamples,
            "journal failure committed a mechanical/SOC/thermal/work half step");
    rejects([&] { (void)session.journal().manifest(); });
    const auto output = scratch("cancel-atomic") / "failed.csv";
    rejects([&] { (void)app::exportPrototypeCompleted(session, output); });
    require(!fs::exists(output) && !fs::exists(app::prototypeManifestPathFor(output)), "failed session exported complete success");
}
void writeFailure() {
    app::PrototypeInteractiveSession session(app::preparePrototype(definition()), 4);
    finish(session);
    const auto directory = scratch("write-failure");
    const auto failed = directory / "failed.csv";
    const auto original = session.journal().bytes();
    rejects([&] {
        (void)app::testing::exportPrototypeCompleted(session, failed, [](app::testing::PrototypeIoPhase phase, std::uint64_t generation) {
            if (phase == app::testing::PrototypeIoPhase::AcceptedWrite && generation == 2)
                throw std::runtime_error("injected file write failure");
        });
    });
    require(!fs::exists(failed) && !fs::exists(app::prototypeManifestPathFor(failed)) && !fs::exists(failed.string() + ".partial"),
            "failed file write left success artifacts");
    require(session.state().recordingComplete && session.journal().bytes() == original, "file failure changed the accepted journal");
    const auto output = directory / "complete.csv";
    const auto exported = app::exportPrototypeCompleted(session, output);
    require(exported.rows == 4 && read(output) == original && vehicle::common::sha256File(output) == exported.csvSha256,
            "retry did not export the immutable journal");
    const auto manifest = vehicle::dynamic_io::parse(read(exported.manifest));
    require(manifest.at("recording_status").str() == "complete" && manifest.at("accepted_steps").array.size() == 3,
            "successful retry manifest incomplete");
    rejects([&] { (void)app::exportPrototypeCompleted(session, output); });
}
} // namespace prototype_session_test
int main(int argc, char** argv) {
    using namespace prototype_session_test;
    try {
        require(argc == 2, "selector required");
        const std::string selector = argv[1];
        if (selector == "run_replay")
            runReplay();
        else if (selector == "cancel_atomic")
            cancelAtomic();
        else if (selector == "write_failure")
            writeFailure();
        else if (selector == "joint_quadrature")
            jointQuadrature();
        else if (selector == "joint_auxiliary_rejection")
            jointAuxiliaryRejection();
        else if (selector == "joint_late_mechanical_rollback")
            jointLateMechanicalRollback();
        else if (selector == "joint_stage_limits")
            jointStageLimits();
        else if (selector == "joint_snapshot_compatibility")
            jointSnapshotCompatibility();
        else if (selector == "fixed_temperature_identity")
            fixedTemperatureIdentity();
        else
            throw std::runtime_error("unknown selector");
        std::cout << "PASS " << (selector == "write_failure" ? "prototype_recording." : "prototype_session.")
                  << selector << " scientific_acceptance=EXCLUDED\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
