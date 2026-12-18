// Native-API observer for PHYS-CORE-1218-P6.
// Calls the unmodified vehicle library and writes primitives. It does not
// decide the energy residual. The independent checker owns that arithmetic.
#include "vehicle/common/sha256.hpp"
#include "vehicle/component_dynamics.hpp"
#include "vehicle/extended.hpp"
#include "vehicle/simulation.hpp"
#include "vehicle/wheel_contact.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
namespace c = vehicle::component;
namespace wc = vehicle::wheel_contact;
using vehicle::component_dynamics::AeroAtReference;
using vehicle::component_dynamics::AeroMode;
using vehicle::component_dynamics::DP54Settings;
using vehicle::component_dynamics::FourWheelPlanar;
using vehicle::component_dynamics::LoadKnot;
using vehicle::component_dynamics::LoadProgram;
using vehicle::component_dynamics::PlanarDefinition;
using vehicle::component_dynamics::PlanarDomain;
using vehicle::component_dynamics::PlanarInitial;
using vehicle::component_dynamics::PlanarState;
using vehicle::component_dynamics::PlanarWheelDefinition;
using c::Vector3;

class Json {
  public:
    explicit Json(std::ostream& out) : out_(out) {
        out_.imbue(std::locale::classic());
        out_ << std::setprecision(17);
    }
    void begin_obj() { value_prefix(); out_ << '{'; depth_.push_back(true); }
    void end_obj() { out_ << '}'; depth_.pop_back(); }
    void begin_arr() { value_prefix(); out_ << '['; depth_.push_back(true); }
    void end_arr() { out_ << ']'; depth_.pop_back(); }
    void key(const char* name) {
        separator();
        out_ << '"' << name << "\":";
        keyed_ = true;
    }
    void n(double value) {
        if (!std::isfinite(value))
            throw std::runtime_error("non-finite observation");
        value_prefix();
        out_ << value;
    }
    void s(std::string_view text) {
        value_prefix();
        out_ << '"';
        for (char ch : text) {
            if (ch == '"' || ch == '\\')
                out_ << '\\';
            out_ << ch;
        }
        out_ << '"';
    }
    void b(bool value) {
        value_prefix();
        out_ << (value ? "true" : "false");
    }
    void vec(const Vector3& value) {
        begin_arr();
        n(value[0]);
        n(value[1]);
        n(value[2]);
        end_arr();
    }
    void finish() { out_ << '\n'; }

  private:
    void separator() {
        if (depth_.empty())
            return;
        if (depth_.back())
            depth_.back() = false;
        else
            out_ << ',';
    }
    void value_prefix() {
        if (keyed_) {
            keyed_ = false;
            return;
        }
        separator();
    }
    std::ostream& out_;
    std::vector<bool> depth_;
    bool keyed_ = false;
};

Vector3 cross(Vector3 a, Vector3 b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
Vector3 add(Vector3 a, Vector3 b) {
    return {a[0] + b[0], a[1] + b[1], a[2] + b[2]};
}

constexpr auto kAssumption = "P6 assumed SI fixture: a=b=1.4 tracks=1.6 h=0.55 ms=1400 mu=50x4 Is=500/1800/2000 Iu=3I J=2 loaded=0.30 Reff=0.32 g_planar=2.5 N=1000 T=300 p=240000; named Z coefficients; not a measured vehicle";
const std::pair<const char*, double> kZ[]{
    {"PCX1", 1}, {"PDX1", 1}, {"PDX2", 0}, {"PDX3", 0}, {"PEX1", 0}, {"PEX2", 0}, {"PEX3", 0}, {"PEX4", 0}, {"PKX1", 1}, {"PKX2", 0}, {"PKX3", 0}, {"PHX1", 0}, {"PHX2", 0}, {"PVX1", 0}, {"PVX2", 0}, {"RBX1", 1}, {"RBX2", 0}, {"RBX3", 0}, {"RCX1", 1}, {"REX1", 0}, {"REX2", 0}, {"RHX1", 0}, {"PTX1", 0}, {"PTX2", 0}, {"PTX3", 0}, {"PCY1", 1}, {"PDY1", 1}, {"PDY2", 0}, {"PDY3", 0}, {"PEY1", 0}, {"PEY2", 0}, {"PEY3", 0}, {"PEY4", 0}, {"PKY1", -1}, {"PKY2", 1}, {"PKY3", 0}, {"PHY1", 0}, {"PHY2", 0}, {"PHY3", 0}, {"PVY1", 0}, {"PVY2", 0}, {"PVY3", 0}, {"PVY4", 0}, {"RBY1", 1}, {"RBY2", 0}, {"RBY3", 0}, {"RCY1", 1}, {"REY1", 0}, {"REY2", 0}, {"RHY1", 0}, {"RHY2", 0}, {"RVY1", 0}, {"RVY2", 0}, {"RVY3", 0}, {"RVY4", 0}, {"RVY5", 0}, {"RVY6", 0}, {"PTY1", 0}, {"PTY2", 0}, {"PEY5", 0}, {"PKY4", 2}, {"PKY5", 0}, {"PKY6", 0}, {"PKY7", 0}, {"PPY1", 0}, {"PPY2", 0}, {"PPY3", 0}, {"PPY4", 0}, {"PPY5", 0}, {"RBY4", 0}, {"LFZO", 1}, {"LCX", 1}, {"LMUX", 1}, {"LEX", 1}, {"LKX", 1}, {"LHX", 1}, {"LVX", 1}, {"LGAX", 1}, {"LCY", 1}, {"LMUY", 1}, {"LEY", 1}, {"LKY", 1}, {"LKYG", 1}, {"LHY", 1}, {"LVY", 1}, {"LGAY", 1}, {"LTR", 1}, {"LRES", 1}, {"LGAZ", 1}, {"LXAL", 1}, {"LYKA", 1}, {"LVYKA", 1}, {"LS", 1}, {"LSGKP", 1}, {"LSGAL", 1}, {"LGYR", 1}, {"LMX", 1}, {"LVMX", 1}, {"LMY", 1}, {"FNOMIN", 1000}};

std::string zBytes() {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << kAssumption << '\n' << std::setprecision(17);
    for (auto [name, value] : kZ)
        out << name << '=' << value << '\n';
    return out.str();
}
c::SourceRecord source(std::string identity, std::string unit, std::string domain = "planar-1", std::string frame = "B", std::string point = "quantity_definition", std::size_t count = 1) {
    c::SourceRecord record;
    record.source = c::Source::Assumed;
    record.sourceReference = "inline:P6-power-balance-assumed";
    record.sourceHash = vehicle::common::sha256(zBytes());
    record.applicableIdentity = std::move(identity);
    record.sourceVersion = "P6-1";
    record.originalUnits = unit;
    record.siUnits = unit;
    record.conversionReference = "identity SI";
    record.frame = std::move(frame);
    record.referencePoint = std::move(point);
    record.quantityDefinition = "explicit assumed SI fixture";
    record.extractionDate = "2026-12-18";
    record.licenseStatus = "original assumption";
    record.uncertainty = "缺失";
    record.domainReference = std::move(domain);
    record.valueRangeSI.assign(count, {-1e100, 1e100});
    record.fixedConstraint = "ideal planar locks; fixed steer; explicit domains; assumed";
    return record;
}
template <class T>
c::Parameter<T> parameter(T value, std::string unit, std::string frame = "B", std::string point = "quantity_definition") {
    std::size_t count = 1;
    if constexpr (!std::is_same_v<T, double>)
        count = value.size();
    return {value, source("P6-planar-assumed-1", unit, "planar-1", frame, point, count)};
}
c::ComponentVehicle componentVehicle() {
    c::VehicleDefinition definition;
    definition.identity = "P6-planar-assumed-1";
    definition.configurationId = "P6";
    definition.loadingId = "P6-fixed";
    definition.definitionSchema = c::definitionSchema;
    definition.geometryContract = c::geometryContract;
    definition.massContract = c::massContract;
    definition.domain = c::ParameterDomain{"geometry-P6", "1", definition.identity, definition.loadingId, c::SourcePolicy::Exploratory, "mathematical only", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero reference angles", "no free suspension", true, {}};
    auto bind = [&](std::string path, auto value, std::string unit, std::string point = "quantity_definition") {
        std::size_t count = 1;
        if constexpr (!std::is_same_v<decltype(value), double>)
            count = value.size();
        auto record = source(definition.identity, unit, "geometry-P6/1", "B", point, count);
        definition.domain->ranges[path] = record.valueRangeSI;
        return c::Parameter<decltype(value)>{value, record};
    };
    definition.geometry.aM = bind("geometry.aM", 1.4, "m");
    definition.geometry.bM = bind("geometry.bM", 1.4, "m");
    definition.geometry.frontTrackM = bind("geometry.frontTrackM", 1.6, "m");
    definition.geometry.rearTrackM = bind("geometry.rearTrackM", 1.6, "m");
    definition.geometry.totalCgHeightM = bind("geometry.totalCgHeightM", .55, "m");
    definition.mass.sprungKg = bind("mass.sprungKg", 1400., "kg");
    definition.mass.sprungInertiaAtCgKgM2 = bind("mass.sprungInertiaAtCgKgM2", c::Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        auto path = "wheels[" + std::to_string(i) + "].";
        auto& wheel = definition.wheels[i];
        wheel.unsprungKg = bind(path + "unsprungKg", 50., "kg");
        wheel.loadedRadiusM = bind(path + "loadedRadiusM", .3, "m");
        wheel.effectiveRadiusM = bind(path + "effectiveRadiusM", .32, "m");
        wheel.unsprungCgFromCenterM = bind(path + "unsprungCgFromCenterM", Vector3{0, 0, 0}, "m", "W_" + std::to_string(i));
        wheel.lockedInertiaAtUnsprungCgKgM2 = bind(path + "lockedInertiaAtUnsprungCgKgM2", c::Tensor3{3, 0, 0, 0, 3, 0, 0, 0, 3}, "kg*m^2", "U0_" + std::to_string(i));
        wheel.spinInertiaKgM2 = bind(path + "spinInertiaKgM2", 2., "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return c::ComponentVehicle(definition);
}
wc::ContactDefinition contactDefinition(const c::ComponentVehicle& vehicle) {
    wc::ContactDefinition definition;
    definition.schema = std::string(wc::configSchema);
    definition.configurationId = "P6-Z";
    definition.component = vehicle;
    definition.lowSpeedContract = std::string(wc::lowSpeedContract);
    definition.kinematicsContract = std::string(wc::kinematicsContract);
    definition.radiusWrenchContract = std::string(wc::radiusWrenchContract);
    definition.vEpsilonMps = {.5, source(vehicle.definition().identity, "m/s", "contact-contract/1", "C", "contact_reference_line")};
    definition.kinematicsSource = source(vehicle.definition().identity, "1", "contact-contract/1");
    definition.radiusClosureSource = definition.kinematicsSource;
    for (std::size_t i = 0; i < 4; ++i) {
        wc::TireDefinition tire;
        tire.wheelId = static_cast<c::WheelId>(i);
        tire.identity = "P6-Z";
        tire.model = vehicle::tire::TireModel{};
        tire.model->provenance = "assumed";
        tire.model->sourceFrame = std::string(wc::canonicalSide);
        tire.model->sourceSchema = std::string(wc::coefficientConvention);
        tire.canonicalSide = std::string(wc::canonicalSide);
        tire.coefficientConvention = std::string(wc::coefficientConvention);
        tire.installationWheelIds = {c::WheelId::FL, c::WheelId::FR, c::WheelId::RL, c::WheelId::RR};
        for (auto [name, value] : kZ)
            wc::bindCoefficient(tire, name, value);
        tire.source = source(tire.identity, std::string(wc::coefficientConvention), "Z/1", "C", "P", 100);
        tire.domain = wc::ContactDomain{"Z", "1", tire.identity, "P6 explicit assumed domain", "assumed", c::Range{100, 10000}, c::Range{0, 60}, c::Range{-10, 10}, c::Range{-200, 200}, c::Range{-2, 2}, c::Range{-.6, .6}, c::Range{-.3, .3}, c::Range{280, 350}, c::Range{180000, 300000}, c::Range{.1, .6}, c::Range{.1, .6}};
        definition.wheels[i] = tire;
    }
    return definition;
}
PlanarDefinition planarDefinition(const wc::ContactDefinition& contact, double torque, double brake, double steer, Vector3 aeroForce, Vector3 aeroMoment, Vector3 aeroPoint, bool aeroOn) {
    PlanarDefinition definition;
    definition.schema = std::string(vehicle::component_dynamics::configSchema);
    definition.configurationId = "P6-planar";
    definition.contact = contact;
    definition.reductionContract = std::string(vehicle::component_dynamics::reductionContract);
    definition.reductionSource = source(contact.component->definition().identity, "1");
    definition.gravityMps2 = parameter(2.5, "m/s^2", "W");
    definition.otherMechanicalLosses = std::string(vehicle::component_dynamics::otherMechanicalLosses);
    for (std::size_t i = 0; i < 4; ++i) {
        auto& wheel = definition.wheels[i];
        wheel.wheelId = static_cast<c::WheelId>(i);
        wheel.steerRad = parameter(i < 2 ? steer : 0.0, "rad");
        wheel.normalLoadN = parameter(1000., "N");
        wheel.temperatureK = parameter(300., "K");
        wheel.pressurePa = parameter(240000., "Pa");
        wheel.roadVelocityWorldMps = parameter(Vector3{0, 0, 0}, "m/s", "W");
    }
    PlanarDomain domain;
    domain.version = "planar-1";
    domain.source = source(contact.component->definition().identity, std::string(vehicle::component_dynamics::domainUnits), "planar-1", "B/W", "quantity_definition", 14);
    domain.timeS = c::Range{0, 10};
    domain.vxBodyMps = c::Range{0, 60};
    domain.vyBodyMps = c::Range{-10, 10};
    domain.yawRateRadS = c::Range{-1.5, 1.5};
    domain.spinRelativeRadS = c::Range{-200, 200};
    domain.steerRad = c::Range{-.15, .15};
    domain.XWorldM = c::Range{-1000, 1000};
    domain.YWorldM = c::Range{-1000, 1000};
    domain.yawUnwrappedRad = c::Range{-10000, 10000};
    domain.wheelAngleRelativeRad = c::Range{-10000, 10000};
    domain.driveTorqueNm = c::Range{-1000, 1000};
    domain.brakeMagnitudeNm = c::Range{0, 1000};
    domain.aeroForceComponentN = c::Range{-10000, 10000};
    domain.aeroMomentComponentNm = c::Range{-10000, 10000};
    definition.domain = domain;
    DP54Settings settings;
    settings.integratorContract = std::string(vehicle::component_dynamics::integratorContract);
    settings.source = source(contact.component->definition().identity, std::string(vehicle::component_dynamics::solverUnits), "planar-1", "B/W", "quantity_definition", 13);
    settings.relativeTolerance = 1e-7;
    settings.positionAbsoluteToleranceM = 1e-9;
    settings.angleAbsoluteToleranceRad = 1e-10;
    settings.linearVelocityAbsoluteToleranceMps = 1e-8;
    settings.angularVelocityAbsoluteToleranceRadS = 1e-8;
    settings.workAbsoluteToleranceJ = 1e-7;
    settings.initialInternalStepS = .001;
    settings.maxInternalStepS = .001;
    settings.safetyFactor = .9;
    settings.minimumFactor = .1;
    settings.maximumFactor = 2;
    settings.maxTrials = 4096;
    settings.maxConsecutiveRejected = 20;
    definition.solver = settings;
    LoadProgram program;
    program.version = std::string(vehicle::component_dynamics::loadProgramContract);
    program.source = source(contact.component->definition().identity, "1");
    program.quantitySources["timeS"] = source(contact.component->definition().identity, "s", "planar-1", "W");
    constexpr const char* names[]{"FL", "FR", "RL", "RR"};
    for (auto name : names) {
        program.quantitySources[std::string("driveTorqueNm.") + name] = source(contact.component->definition().identity, "N*m");
        program.quantitySources[std::string("brakeMagnitudeNm.") + name] = source(contact.component->definition().identity, "N*m");
    }
    program.quantitySources["aero.pointB"] = source(contact.component->definition().identity, "m", "planar-1", "B", "G0-planar-total", 3);
    program.quantitySources["aero.forceB"] = source(contact.component->definition().identity, "N", "planar-1", "B", "G0-planar-total", 3);
    program.quantitySources["aero.momentAtPointBNm"] = source(contact.component->definition().identity, "N*m", "planar-1", "B", "G0-planar-total", 3);
    for (double time : {0., 10.}) {
        LoadKnot knot;
        knot.timeS = time;
        for (std::size_t i = 0; i < 4; ++i) {
            knot.driveTorqueNm[i] = torque;
            knot.brakeMagnitudeNm[i] = brake;
        }
        knot.aero = AeroAtReference{aeroOn ? AeroMode::PrescribedWrench : AeroMode::Disabled, "G0-planar-total", aeroPoint, aeroOn ? aeroForce : Vector3{0, 0, 0}, aeroOn ? aeroMoment : Vector3{0, 0, 0}};
        program.knots.push_back(knot);
    }
    definition.program = program;
    return definition;
}

void writeExtendedSample(Json& json, const vehicle::ExtendedSnapshot& snap) {
    json.begin_obj();
    json.key("t");
    json.n(snap.motion.timeS);
    json.key("v");
    json.n(snap.motion.speedMps);
    json.key("s");
    json.n(snap.motion.positionM);
    json.key("vy");
    json.n(snap.lateralVelocityMps);
    json.key("yaw_rate");
    json.n(snap.yawRateRadS);
    json.key("faero");
    json.n(snap.motion.aeroForceN);
    json.key("f_drive_equivalent");
    json.n(snap.motion.driveForceN);
    json.key("recorded_source_w");
    json.n(snap.sourcePowerW);
    json.key("recorded_k_trans");
    json.n(snap.motion.kineticEnergyJ);
    json.key("recorded_k_wheel");
    json.n(snap.wheelKineticEnergyJ);
    json.key("recorded_u");
    json.n(snap.motion.potentialEnergyJ);
    json.key("recorded_source_j");
    json.n(snap.sourceWorkJ);
    json.key("recorded_aero_j");
    json.n(snap.aeroWorkJ);
    json.key("recorded_slip_j");
    json.n(snap.slipEnergyJ);
    json.key("recorded_brake_j");
    json.n(snap.brakeEnergyJ);
    json.key("recorded_roll_j");
    json.n(snap.rollingEnergyJ);
    json.key("recorded_eb_j");
    json.n(snap.engineBrakeEnergyJ);
    json.key("recorded_residual_j");
    json.n(snap.mechanicalEnergyResidualJ);
    json.key("axles");
    json.begin_arr();
    for (const auto& axle : snap.axles) {
        json.begin_obj();
        json.key("omega");
        json.n(axle.wheelSpeedRadS);
        json.key("fx");
        json.n(axle.longitudinalForceN);
        json.key("td");
        json.n(axle.driveTorqueNm);
        json.key("tb");
        json.n(axle.brakeTorqueNm);
        json.key("tr");
        json.n(axle.rollingTorqueNm);
        json.key("te");
        json.n(axle.engineBrakeTorqueNm);
        json.end_obj();
    }
    json.end_arr();
    json.end_obj();
}
void runExtended(Json& json, const char* id, vehicle::Powertrain powertrain, double throttle, double brake, double speed, double drag, double rolling, double wind, double grade, double steer, double cross, double crossArea, double accessory) {
    auto config = vehicle::assumedExtendedDemo(powertrain);
    config.base.throttle = throttle;
    config.base.brake = brake;
    config.base.initialSpeedMps = speed;
    config.base.durationS = 0.12;
    config.base.stepS = 0.002;
    config.base.dragAreaM2 = drag;
    config.base.rollingCoefficient = rolling;
    config.base.windMps = wind;
    config.base.roadGrade = grade;
    config.steerAngleRad = steer;
    config.crossWindMps = cross;
    config.crossWindDragAreaM2 = crossArea;
    config.accessoryPowerW = accessory;
    config.roofDragAreaM2 = 0;
    vehicle::ExtendedExperiment experiment(config);
    json.begin_obj();
    json.key("id");
    json.s(id);
    json.key("path");
    json.s("ExtendedExperiment");
    json.key("powertrain");
    json.s(powertrain == vehicle::Powertrain::Electric ? "electric" : "combustion");
    json.key("mass_kg");
    json.n(config.base.massKg + config.payloadKg);
    json.key("yaw_inertia_kgm2");
    json.n(config.lateralAssumed.yawInertiaKgM2);
    json.key("wheel_inertia_kgm2");
    json.n(config.wheelInertiaKgM2);
    json.key("radius_m");
    json.n(config.base.wheelRadiusM);
    json.key("grade");
    json.n(config.base.roadGrade);
    json.key("wind_mps");
    json.n(config.base.windMps);
    json.key("cross_wind_mps");
    json.n(config.crossWindMps);
    json.key("cross_wind_area_m2");
    json.n(config.crossWindDragAreaM2);
    json.key("drag_area_m2");
    json.n(config.base.dragAreaM2);
    json.key("roof_drag_area_m2");
    json.n(config.roofDragAreaM2);
    json.key("altitude_m");
    json.n(config.altitudeM);
    json.key("ambient_k");
    json.n(config.ambientTemperatureK);
    json.key("steer_rad");
    json.n(config.steerAngleRad);
    json.key("fuel_chemical_closure");
    json.b(false);
    json.key("battery_account");
    json.b(false);
    json.key("samples");
    json.begin_arr();
    writeExtendedSample(json, experiment.snapshot());
    while (experiment.snapshot().motion.status != vehicle::RunStatus::Completed) {
        experiment.step();
        writeExtendedSample(json, experiment.snapshot());
    }
    json.end_arr();
    json.end_obj();
}
void writeLegacySample(Json& json, const vehicle::Snapshot& snap) {
    json.begin_obj();
    json.key("t");
    json.n(snap.timeS);
    json.key("v");
    json.n(snap.speedMps);
    json.key("s");
    json.n(snap.positionM);
    json.key("f_drive");
    json.n(snap.driveForceN);
    json.key("f_brake");
    json.n(snap.brakeForceN);
    json.key("f_roll");
    json.n(snap.rollingForceN);
    json.key("f_aero");
    json.n(snap.aeroForceN);
    json.key("f_gravity_t");
    json.n(snap.gravityAlongRoadForceN);
    json.key("reaction");
    json.n(snap.domainReactionN);
    json.key("shaft_torque");
    json.n(snap.shaftTorqueNm);
    json.key("shaft_omega");
    json.n(snap.shaftSpeedRadS);
    json.key("recorded_k");
    json.n(snap.kineticEnergyJ);
    json.key("recorded_u");
    json.n(snap.potentialEnergyJ);
    json.key("recorded_work");
    json.n(snap.workJ);
    json.key("recorded_diss");
    json.n(snap.dissipatedEnergyJ);
    json.key("recorded_residual");
    json.n(snap.energyResidualJ);
    json.key("recorded_mech_power");
    json.n(snap.mechanicalPowerW);
    json.end_obj();
}
void runLegacy(Json& json, const char* id, double throttle, double brake, double speed, double drag, double rolling, double wind, double grade) {
    vehicle::Config config;
    config.powertrain = vehicle::Powertrain::Electric;
    config.throttle = throttle;
    config.brake = brake;
    config.initialSpeedMps = speed;
    config.durationS = 0.12;
    config.stepS = 0.002;
    config.dragAreaM2 = drag;
    config.rollingCoefficient = rolling;
    config.windMps = wind;
    config.roadGrade = grade;
    vehicle::Experiment experiment(config);
    json.begin_obj();
    json.key("id");
    json.s(id);
    json.key("path");
    json.s("Experiment");
    json.key("mass_kg");
    json.n(config.massKg);
    json.key("radius_m");
    json.n(config.wheelRadiusM);
    json.key("grade");
    json.n(config.roadGrade);
    json.key("wind_mps");
    json.n(config.windMps);
    json.key("drag_area_m2");
    json.n(config.dragAreaM2);
    json.key("rho");
    json.n(config.airDensityKgM3);
    json.key("fuel_chemical_closure");
    json.b(false);
    json.key("battery_account");
    json.b(false);
    json.key("contact_force_resolved");
    json.b(false);
    json.key("samples");
    json.begin_arr();
    writeLegacySample(json, experiment.snapshot());
    while (experiment.snapshot().status != vehicle::RunStatus::Completed) {
        experiment.step();
        writeLegacySample(json, experiment.snapshot());
    }
    json.end_arr();
    json.end_obj();
}

void writeBasis(Json& json, const char* name, const wc::ContactEvaluation& contact, int column) {
    json.key(name);
    json.begin_arr();
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& matrix = contact.wheels[i].contactToBody;
        json.begin_arr();
        json.n(matrix[0 * 3 + column]);
        json.n(matrix[1 * 3 + column]);
        json.n(matrix[2 * 3 + column]);
        json.end_arr();
    }
    json.end_arr();
}
void writePoints(Json& json, const char* name, const wc::ContactEvaluation& contact, bool contactPoint) {
    json.key(name);
    json.begin_arr();
    for (std::size_t i = 0; i < 4; ++i)
        json.vec(contactPoint ? contact.wheels[i].contactPointB : contact.wheels[i].wheelCenterB);
    json.end_arr();
}
void writeAxles(Json& json, const wc::ContactEvaluation& contact) {
    json.key("axle");
    json.begin_arr();
    for (std::size_t i = 0; i < 4; ++i)
        json.vec(contact.wheels[i].axleB);
    json.end_arr();
}
void writePlanarSampleFixed(Json& json, const FourWheelPlanar& model, const PlanarState& state) {
    const auto stage = model.evaluate(state, "p6-observe");
    json.begin_obj();
    json.key("t");
    json.n(state.timeS);
    json.key("u");
    json.n(state.y[0]);
    json.key("v");
    json.n(state.y[1]);
    json.key("r");
    json.n(state.y[2]);
    auto array4 = [&](const char* name, auto getter) {
        json.key(name);
        json.begin_arr();
        for (std::size_t i = 0; i < 4; ++i)
            json.n(getter(i));
        json.end_arr();
    };
    array4("spin", [&](std::size_t i) { return state.y[10 + i]; });
    array4("omega", [&](std::size_t i) { return stage.contact.wheels[i].omegaRadS; });
    array4("vx", [&](std::size_t i) { return stage.contact.wheels[i].vxMps; });
    array4("vy", [&](std::size_t i) { return stage.contact.wheels[i].vyMps; });
    array4("fx", [&](std::size_t i) { return stage.contact.wheels[i].forceC.FxN; });
    array4("fy", [&](std::size_t i) { return stage.contact.wheels[i].forceC.FyN; });
    array4("tau", [&](std::size_t i) { return stage.contact.wheels[i].tauSpinNm; });
    array4("re", [&](std::size_t i) { return stage.contact.wheels[i].effectiveRadiusM; });
    array4("loaded", [&](std::size_t i) { return stage.contact.wheels[i].currentLoadedRadiusM; });
    array4("gamma", [&](std::size_t i) { return stage.contact.wheels[i].gammaRad; });
    array4("td", [&](std::size_t i) { return *stage.load.driveTorqueNm[i]; });
    array4("tb_mag", [&](std::size_t i) { return *stage.load.brakeMagnitudeNm[i]; });
    array4("published_wheel_w", [&](std::size_t i) { return stage.contact.wheels[i].wheelPowerW; });
    array4("published_road_w", [&](std::size_t i) { return stage.contact.wheels[i].roadPowerW; });
    array4("published_diss_w", [&](std::size_t i) { return stage.contact.wheels[i].dissipationW; });
    writeBasis(json, "ex", stage.contact, 0);
    writeBasis(json, "ey", stage.contact, 1);
    writePoints(json, "contact_b", stage.contact, true);
    writePoints(json, "center_b", stage.contact, false);
    writeAxles(json, stage.contact);
    json.key("f_aero");
    json.vec(*stage.load.aero->forceB);
    json.key("m_aero_point");
    json.vec(*stage.load.aero->momentAtPointBNm);
    json.key("aero_point");
    json.vec(*stage.load.aero->pointB);
    json.key("published_f");
    json.vec(stage.totalForceB);
    json.key("published_m_g");
    json.vec(stage.totalMomentAtGBNm);
    json.key("published_aero_m_g");
    json.vec(stage.aeroMomentAtGBNm);
    json.key("work");
    json.begin_arr();
    for (std::size_t i = 0; i < 5; ++i)
        json.n(state.y[14 + i]);
    json.end_arr();
    json.key("published_k");
    json.n(stage.kineticEnergyJ);
    json.key("published_source_w");
    json.n(stage.sourcePowerW);
    json.key("published_aero_w");
    json.n(stage.aeroPowerW);
    json.key("published_road_w");
    json.n(stage.roadPowerW);
    json.key("published_diss_w");
    json.n(stage.contactDissipationW);
    json.key("published_brake_w");
    json.n(stage.brakeDissipationW);
    json.key("published_residual_w");
    json.n(stage.energyDerivativeResidualW);
    json.end_obj();
}
void runPlanar(Json& json, const wc::ContactDefinition& contact, const char* id, double u, double vy, double yaw, double spin, double torque, double brake, double steer, double duration, Vector3 force, Vector3 moment, Vector3 point, bool aeroOn) {
    FourWheelPlanar model(planarDefinition(contact, torque, brake, steer, force, moment, point, aeroOn));
    const auto& mass = model.definition().contact->component->massProperties();
    const auto& geometry = model.definition().contact->component->geometry();
    PlanarInitial initial;
    initial.timeS = 0;
    initial.vxBodyMps = u;
    initial.vyBodyMps = vy;
    initial.yawRateRadS = yaw;
    initial.XWorldM = 0;
    initial.YWorldM = 0;
    initial.yawUnwrappedRad = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        initial.wheelAngleRelativeRad[i] = 0;
        initial.spinRelativeRadS[i] = spin;
    }
    auto state = model.initialize(initial);
    json.begin_obj();
    json.key("id");
    json.s(id);
    json.key("path");
    json.s("FourWheelPlanar");
    json.key("mass_kg");
    json.n(mass.totalMassKg.value);
    json.key("iz_kgm2");
    json.n(mass.totalLockedInertiaAtCgKgM2.value[8]);
    json.key("spin_inertia_kgm2");
    json.begin_arr();
    for (double inertia : mass.spinInertiaKgM2)
        json.n(inertia);
    json.end_arr();
    json.key("gravity_mps2");
    json.n(*model.definition().gravityMps2.value);
    json.key("cg");
    json.vec(geometry.totalCgM);
    json.key("vertical_free");
    json.b(false);
    json.key("fuel_chemical_closure");
    json.b(false);
    json.key("battery_account");
    json.b(false);
    json.key("samples");
    json.begin_arr();
    writePlanarSampleFixed(json, model, state);
    const int slices = std::max(1, static_cast<int>(std::lround(duration / 0.01)));
    for (int slice = 1; slice <= slices; ++slice) {
        const double target = duration * slice / slices;
        auto advanced = model.advance(state, {std::string(id) + "-" + std::to_string(slice), target});
        state = advanced.finalState;
        writePlanarSampleFixed(json, model, state);
    }
    json.end_arr();
    json.end_obj();
}

void writeWheel(Json& json, const wc::WheelEvaluation& wheel, Vector3 carrier, Vector3 road) {
    const auto& matrix = wheel.contactToBody;
    json.begin_obj();
    json.key("fx");
    json.n(wheel.forceC.FxN);
    json.key("fy");
    json.n(wheel.forceC.FyN);
    json.key("ex");
    json.vec(Vector3{matrix[0], matrix[3], matrix[6]});
    json.key("ey");
    json.vec(Vector3{matrix[1], matrix[4], matrix[7]});
    json.key("axle");
    json.vec(wheel.axleB);
    json.key("gamma");
    json.n(wheel.gammaRad);
    json.key("loaded");
    json.n(wheel.currentLoadedRadiusM);
    json.key("re");
    json.n(wheel.effectiveRadiusM);
    json.key("omega");
    json.n(wheel.omegaRadS);
    json.key("spin");
    json.n(wheel.spinRelativeRadS);
    json.key("vx");
    json.n(wheel.vxMps);
    json.key("vy");
    json.n(wheel.vyMps);
    json.key("center");
    json.vec(wheel.wheelCenterB);
    json.key("contact");
    json.vec(wheel.contactPointB);
    json.key("v_center");
    json.vec(wheel.wheelCenterVelocityB);
    json.key("carrier_omega");
    json.vec(carrier);
    json.key("road");
    json.vec(road);
    json.key("published_force");
    json.vec(wheel.tangentialForceB);
    json.key("published_m_center");
    json.vec(wheel.momentAtWheelCenterBNm);
    json.key("published_m_ref");
    json.vec(wheel.momentAtReferenceBNm);
    json.key("published_couple");
    json.vec(wheel.radiusCoupleBNm);
    json.key("published_tau");
    json.n(wheel.tauSpinNm);
    json.key("published_wheel_w");
    json.n(wheel.wheelPowerW);
    json.key("published_road_w");
    json.n(wheel.roadPowerW);
    json.key("published_diss_w");
    json.n(wheel.dissipationW);
    json.key("published_couple_w");
    json.n(wheel.radiusCouplePowerW);
    json.end_obj();
}
wc::ContactStage makeStage(const wc::FourWheelContact& contact, const char* id, Vector3 point, Vector3 velocity, Vector3 rate, Vector3 omega) {
    wc::ContactStage stage;
    stage.configurationSha256 = contact.configurationSha256();
    stage.stageId = id;
    stage.timeS = 0;
    stage.referenceMotion = wc::ReferenceMotion{id, point, velocity, rate, omega};
    const auto& geometry = contact.definition().component->geometry();
    for (std::size_t i = 0; i < 4; ++i) {
        stage.wheels[i] = wc::WheelContactInput{
            static_cast<c::WheelId>(i), geometry.wheelCenterM[i], Vector3{0, 0, 0}, geometry.contactPointM[i],
            Vector3{0, 0, 1}, Vector3{1, 0, 0}, Vector3{0, 1, 0}, omega, 12.5, Vector3{0.15, 0, 0}, 1000., 300., 240000.};
    }
    return stage;
}
void writeFrame(Json& json, const char* name, const wc::ContactEvaluation& evaluation, const wc::ReferenceMotion& motion) {
    json.key(name);
    json.begin_obj();
    json.key("point");
    json.vec(*motion.pointB);
    json.key("v");
    json.vec(*motion.linearVelocityB);
    json.key("omega");
    json.vec(*motion.bodyAngularVelocityB);
    json.key("point_rate");
    json.vec(*motion.pointRateInB);
    json.key("wheels");
    json.begin_arr();
    for (const auto& wheel : evaluation.wheels)
        writeWheel(json, wheel, *motion.bodyAngularVelocityB, Vector3{0.15, 0, 0});
    json.end_arr();
    json.end_obj();
}
void runContactFrames(Json& json, const wc::ContactDefinition& contactDef) {
    wc::FourWheelContact contact(contactDef);
    const Vector3 omega{0, 0, 0.12};
    const Vector3 pointA{0, 0, 0};
    const Vector3 velocityA{3.6, 0.25, 0};
    const Vector3 pointB{0.30, -0.10, 0.15};
    const Vector3 velocityB = add(velocityA, cross(omega, pointB));
    const Vector3 nonrigidRate{0.25, -0.04, 0};
    auto stageA = makeStage(contact, "rigid-A", pointA, velocityA, Vector3{0, 0, 0}, omega);
    auto stageB = makeStage(contact, "rigid-B", pointB, velocityB, Vector3{0, 0, 0}, omega);
    auto stageN = makeStage(contact, "nonrigid-B", pointB, velocityB, nonrigidRate, omega);
    auto evalA = contact.evaluate(stageA);
    auto evalB = contact.evaluate(stageB);
    auto evalN = contact.evaluate(stageN);
    json.begin_obj();
    json.key("path");
    json.s("FourWheelContact");
    json.key("road_velocity_b");
    json.vec(Vector3{0.15, 0, 0});
    json.key("carrier_omega_b");
    json.vec(omega);
    json.key("spin_rad_s");
    json.n(12.5);
    writeFrame(json, "rigid_a", evalA, *stageA.referenceMotion);
    writeFrame(json, "rigid_b", evalB, *stageB.referenceMotion);
    writeFrame(json, "nonrigid_reeval", evalN, *stageN.referenceMotion);
    json.end_obj();
}

void observe(std::ostream& out) {
    Json json(out);
    json.begin_obj();
    json.key("scientific_validation");
    json.s("unvalidated");
    json.key("provenance");
    json.s("assumed");
    json.key("baseline");
    json.s("3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a");
    json.key("g_mps2");
    json.n(9.80665);
    json.key("extended_sample_policy");
    json.s("every_public_step_0.002_duration_0.12");
    json.key("extended");
    json.begin_arr();
    runExtended(json, "extended_coast", vehicle::Powertrain::Electric, 0, 0, 20, 0, 0, 0, 0, 0, 0, 1.2, 0);
    runExtended(json, "extended_drive", vehicle::Powertrain::Electric, 0.35, 0, 12, 0.3, 0.008, 0, 0, 0, 0, 1.2, 0);
    runExtended(json, "extended_brake", vehicle::Powertrain::Combustion, 0, 0.35, 18, 0.3, 0.008, 0, 0, 0, 0, 1.2, 0);
    runExtended(json, "extended_turn_left", vehicle::Powertrain::Electric, 0, 0, 12, 0, 0, 0, 0, 0.04, 0, 1.2, 0);
    runExtended(json, "extended_turn_right", vehicle::Powertrain::Electric, 0, 0, 12, 0, 0, 0, 0, -0.04, 0, 1.2, 0);
    runExtended(json, "extended_tailwind", vehicle::Powertrain::Electric, 0, 0, 8, 0.65, 0, 30, 0, 0, 0, 1.2, 0);
    runExtended(json, "extended_crosswind", vehicle::Powertrain::Electric, 0, 0, 12, 0, 0, 0, 0, 0, 10, 1.2, 0);
    runExtended(json, "extended_grade", vehicle::Powertrain::Electric, 0, 0, 12, 0, 0, 0, 0.04, 0, 0, 1.2, 0);
    json.end_arr();
    json.key("legacy");
    json.begin_arr();
    runLegacy(json, "legacy_coast", 0, 0, 15, 0, 0, 0, 0);
    runLegacy(json, "legacy_tailwind", 0, 0, 8, 0.65, 0, 25, 0);
    runLegacy(json, "legacy_drive", 0.4, 0, 6, 0.3, 0.01, 0, 0.02);
    json.end_arr();
    const auto vehicle = componentVehicle();
    const auto contact = contactDefinition(vehicle);
    json.key("planar");
    json.begin_arr();
    const Vector3 zero{0, 0, 0};
    const Vector3 parked{0, 0, 0.55};
    runPlanar(json, contact, "planar_coast", 3.2, 0, 0, 10, 0, 0, 0, 0.05, zero, zero, parked, false);
    runPlanar(json, contact, "planar_drive", 3.2, 0, 0, 10, 12, 0, 0, 0.05, zero, zero, parked, false);
    runPlanar(json, contact, "planar_brake", 3.2, 0, 0, 12, 0, 6, 0, 0.05, zero, zero, parked, false);
    runPlanar(json, contact, "planar_turn_left", 3.2, 0, 0, 10, 0, 0, 0.03, 0.05, zero, zero, parked, false);
    runPlanar(json, contact, "planar_turn_right", 3.2, 0, 0, 10, 0, 0, -0.03, 0.05, zero, zero, parked, false);
    runPlanar(json, contact, "planar_yaw_hold", 3.2, 0.2, 0.08, 10, 0, 0, 0, 0.04, zero, zero, parked, false);
    runPlanar(json, contact, "planar_aero_offset", 3.2, 0.12, 0.04, 10, 8, 0, 0, 0.04, Vector3{25, 35, 0}, Vector3{0, 0, 2}, Vector3{0.35, -0.08, 0.8}, true);
    json.end_arr();
    json.key("contact_frames");
    runContactFrames(json, contact);
    json.end_obj();
    json.finish();
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: p6_power_probe <observations.json>\n";
        return 2;
    }
    try {
        std::ofstream out(argv[1]);
        if (!out)
            throw std::runtime_error("cannot write observations");
        observe(out);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
