// PHYS-CORE-1218-P7 implementation rerun.
// Calls the unmodified vehicle library. Analytic expectations live in
// analytic_check.py and do not include these headers.

#include "vehicle/common/sha256.hpp"
#include "vehicle/component_vehicle.hpp"
#include "vehicle/extended.hpp"
#include "vehicle/lateral.hpp"
#include "vehicle/prototype_aero.hpp"
#include "vehicle/tire.hpp"

#include <cmath>
#include <cstddef>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <type_traits>
#include <vector>

namespace {

struct Row {
    std::string id, predecessor, role, entry, question, key, value;
};

std::string num(double value) {
    if (std::isnan(value))
        return "nan";
    if (std::isinf(value))
        return std::signbit(value) ? "-inf" : "inf";
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out.setf(std::ios::scientific);
    out << std::setprecision(17) << value;
    return out.str();
}

std::string clean(std::string text) {
    for (char& c : text) {
        if (c == '\t' || c == '\n' || c == '\r')
            c = ' ';
    }
    return text;
}

class Table {
  public:
    void begin(std::string id, std::string predecessor, std::string role, std::string entry, std::string question) {
        id_ = std::move(id);
        predecessor_ = std::move(predecessor);
        role_ = std::move(role);
        entry_ = std::move(entry);
        question_ = std::move(question);
    }
    void put(const std::string& key, double value) { put(key, num(value)); }
    void put(const std::string& key, int value) { put(key, std::to_string(value)); }
    void put(const std::string& key, std::string value) {
        rows_.push_back(Row{id_, predecessor_, role_, entry_, question_, key, clean(std::move(value))});
    }
    bool write(const std::filesystem::path& path) const {
        std::ofstream out(path);
        if (!out)
            return false;
        out << "id\tpredecessor\trole\tentry\tquestion\tkey\tvalue\n";
        for (const auto& row : rows_)
            out << row.id << '\t' << row.predecessor << '\t' << row.role << '\t' << row.entry << '\t' << row.question
                << '\t' << row.key << '\t' << row.value << '\n';
        return static_cast<bool>(out);
    }

  private:
    std::string id_, predecessor_, role_, entry_, question_;
    std::vector<Row> rows_;
};

const char* statusName(vehicle::RunStatus status) {
    switch (status) {
    case vehicle::RunStatus::Ready:
        return "ready";
    case vehicle::RunStatus::Running:
        return "running";
    case vehicle::RunStatus::Paused:
        return "paused";
    case vehicle::RunStatus::Completed:
        return "completed";
    case vehicle::RunStatus::Failed:
        return "failed";
    }
    return "unknown";
}

struct StepRow {
    int index = 0;
    double timeS = 0, dtS = 0, speedMps = 0, arcM = 0, worldXM = 0, headingRad = 0, vyMps = 0, yawRateRadS = 0;
};

void writeSteps(const std::filesystem::path& path, const std::vector<StepRow>& steps) {
    std::ofstream out(path);
    out.imbue(std::locale::classic());
    out.setf(std::ios::scientific);
    out << std::setprecision(17);
    out << "i\tt_s\tdt_s\tv_mps\tarc_m\tworld_x_m\theading_rad\tvy_mps\tyaw_rate_rad_s\n";
    for (const auto& step : steps)
        out << step.index << '\t' << step.timeS << '\t' << step.dtS << '\t' << step.speedMps << '\t' << step.arcM << '\t'
            << step.worldXM << '\t' << step.headingRad << '\t' << step.vyMps << '\t' << step.yawRateRadS << '\n';
}

StepRow capture(const vehicle::ExtendedSnapshot& snap, int index, double dt) {
    StepRow row;
    row.index = index;
    row.timeS = snap.motion.timeS;
    row.dtS = dt;
    row.speedMps = snap.motion.speedMps;
    row.arcM = snap.motion.positionM;
    row.worldXM = snap.worldXPositionM;
    row.headingRad = snap.headingRad;
    row.vyMps = snap.lateralVelocityMps;
    row.yawRateRadS = snap.yawRateRadS;
    return row;
}

void putEndState(Table& table, const vehicle::ExtendedConfig& cfg, const vehicle::ExtendedSnapshot& snap, int steps, const std::string& error) {
    const double mass = cfg.base.massKg + cfg.payloadKg;
    table.put("mass_total_kg", mass);
    table.put("lateral_mass_stored_kg", cfg.lateralAssumed.massKg);
    table.put("yaw_inertia_kg_m2", cfg.lateralAssumed.yawInertiaKgM2);
    table.put("a_m", cfg.lateralAssumed.frontAxleToCgM);
    table.put("b_m", cfg.lateralAssumed.rearAxleToCgM);
    table.put("cf_n_per_rad", cfg.lateralAssumed.frontCorneringStiffnessNPerRad);
    table.put("cr_n_per_rad", cfg.lateralAssumed.rearCorneringStiffnessNPerRad);
    table.put("wheelbase_m", cfg.wheelbaseM);
    table.put("cg_height_m", cfg.cgHeightM);
    table.put("front_static_fraction", cfg.frontStaticLoadFraction);
    table.put("wheel_radius_m", cfg.base.wheelRadiusM);
    table.put("friction_coefficient", cfg.base.frictionCoefficient);
    table.put("steps", steps);
    table.put("time_s", snap.motion.timeS);
    table.put("status", statusName(snap.motion.status));
    table.put("speed_mps", snap.motion.speedMps);
    table.put("arc_m", snap.motion.positionM);
    table.put("world_x_m", snap.worldXPositionM);
    table.put("world_x_motion_m", snap.motion.worldXPositionM);
    table.put("vy_mps", snap.lateralVelocityMps);
    table.put("yaw_rate_rad_s", snap.yawRateRadS);
    table.put("ay_mps2", snap.lateralAccelerationMps2);
    table.put("heading_rad", snap.headingRad);
    table.put("kinetic_energy_j", snap.motion.kineticEnergyJ);
    table.put("mechanical_residual_j", snap.mechanicalEnergyResidualJ);
    table.put("source_power_w", snap.sourcePowerW);
    table.put("drive_force_n", snap.motion.driveForceN);
    table.put("shaft_torque_nm", snap.motion.shaftTorqueNm);
    table.put("shaft_speed_rad_s", snap.motion.shaftSpeedRadS);
    table.put("mechanical_power_w", snap.motion.mechanicalPowerW);
    table.put("front_fz_n", snap.axles[0].normalForceN);
    table.put("rear_fz_n", snap.axles[1].normalForceN);
    table.put("front_fx_n", snap.axles[0].longitudinalForceN);
    table.put("rear_fx_n", snap.axles[1].longitudinalForceN);
    table.put("front_mu", snap.axles[0].effectiveFriction);
    table.put("rear_mu", snap.axles[1].effectiveFriction);
    table.put("front_drive_torque_nm", snap.axles[0].driveTorqueNm);
    table.put("rear_drive_torque_nm", snap.axles[1].driveTorqueNm);
    table.put("front_omega_rad_s", snap.axles[0].wheelSpeedRadS);
    table.put("rear_omega_rad_s", snap.axles[1].wheelSpeedRadS);
    table.put("front_left_fz_n", snap.axles[0].leftNormalForceN);
    table.put("front_right_fz_n", snap.axles[0].rightNormalForceN);
    table.put("internal_substeps", static_cast<int>(snap.internalSubsteps));
    table.put("error", error.empty() ? "none" : error);
}

vehicle::ExtendedSnapshot runCompleted(vehicle::ExtendedConfig cfg, int& steps, std::string& error) {
    vehicle::ExtendedExperiment experiment(cfg);
    steps = 0;
    const int cap = static_cast<int>(std::ceil(cfg.base.durationS / cfg.base.stepS)) + 3;
    try {
        while (experiment.snapshot().motion.status != vehicle::RunStatus::Completed) {
            experiment.step();
            ++steps;
            if (steps > cap) {
                error = "public step cap exceeded";
                break;
            }
        }
    } catch (const std::exception& failure) {
        error = failure.what();
    }
    return experiment.snapshot();
}

void runRecorded(Table& table, const std::filesystem::path& stepPath, vehicle::ExtendedConfig cfg) {
    std::vector<StepRow> steps;
    int count = 0;
    std::string error;
    try {
        vehicle::ExtendedExperiment experiment(cfg);
        auto current = experiment.snapshot();
        steps.push_back(capture(current, 0, 0));
        double previous = current.motion.timeS;
        const int cap = static_cast<int>(std::ceil(cfg.base.durationS / cfg.base.stepS)) + 3;
        while (experiment.snapshot().motion.status != vehicle::RunStatus::Completed) {
            experiment.step();
            current = experiment.snapshot();
            ++count;
            steps.push_back(capture(current, count, current.motion.timeS - previous));
            previous = current.motion.timeS;
            if (count > cap) {
                error = "public step cap exceeded";
                break;
            }
        }
        putEndState(table, experiment.config(), current, count, error);
    } catch (const std::exception& failure) {
        table.put("error", failure.what());
        table.put("steps", count);
    }
    writeSteps(stepPath, steps);
    table.put("step_file", stepPath.filename().string());
}

vehicle::lateral::Parameters symmetricCounterexample() {
    vehicle::lateral::Parameters parameters;
    parameters.massKg = 1500;
    parameters.yawInertiaKgM2 = 2500;
    parameters.frontAxleToCgM = 1.4;
    parameters.rearAxleToCgM = 1.4;
    parameters.frontCorneringStiffnessNPerRad = 120000;
    parameters.rearCorneringStiffnessNPerRad = 120000;
    return parameters;
}

void putLateralInputs(Table& table, const vehicle::lateral::Parameters& parameters, const vehicle::lateral::State& state,
                      double speed, double steer, double step) {
    table.put("mass_kg", parameters.massKg);
    table.put("yaw_inertia_kg_m2", parameters.yawInertiaKgM2);
    table.put("a_m", parameters.frontAxleToCgM);
    table.put("b_m", parameters.rearAxleToCgM);
    table.put("cf_n_per_rad", parameters.frontCorneringStiffnessNPerRad);
    table.put("cr_n_per_rad", parameters.rearCorneringStiffnessNPerRad);
    table.put("vx_mps", speed);
    table.put("vy0_mps", state.lateralVelocityMps);
    table.put("r0_rad_s", state.yawRateRadS);
    table.put("steer_rad", steer);
    table.put("h_s", step);
    table.put("provenance", "assumed");
}

void oneLateralStep(Table& table, double speed, double step) {
    const auto parameters = symmetricCounterexample();
    vehicle::lateral::State state;
    state.lateralVelocityMps = 0.001;
    state.yawRateRadS = 0;
    putLateralInputs(table, parameters, state, speed, 0, step);
    try {
        const auto next = vehicle::lateral::advance(parameters, state, speed, 0, step);
        table.put("threw", 0);
        table.put("vy_mps", next.lateralVelocityMps);
        table.put("yaw_rate_rad_s", next.yawRateRadS);
        table.put("error", "none");
    } catch (const std::exception& failure) {
        table.put("threw", 1);
        table.put("vy_mps", std::numeric_limits<double>::quiet_NaN());
        table.put("yaw_rate_rad_s", std::numeric_limits<double>::quiet_NaN());
        table.put("error", failure.what());
    }
}

void belowFloor(Table& table) {
    const auto parameters = symmetricCounterexample();
    vehicle::lateral::State state;
    state.lateralVelocityMps = 0.001;
    const double speed = std::nextafter(vehicle::lateral::minimumSpeedMps, 0.0);
    putLateralInputs(table, parameters, state, speed, 0, 0.01);
    table.put("minimum_speed_mps", vehicle::lateral::minimumSpeedMps);
    try {
        const auto next = vehicle::lateral::advance(parameters, state, speed, 0, 0.01);
        table.put("threw", 0);
        table.put("vy_mps", next.lateralVelocityMps);
        table.put("error", "none");
    } catch (const std::exception& failure) {
        table.put("threw", 1);
        table.put("error", failure.what());
    }
}

vehicle::ExtendedConfig coastBase() {
    auto cfg = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    cfg.base.initialSpeedMps = 20;
    cfg.base.durationS = 2;
    cfg.base.stepS = 0.001;
    cfg.base.throttle = 0;
    cfg.base.brake = 0;
    cfg.base.dragAreaM2 = 0;
    cfg.base.rollingCoefficient = 0;
    cfg.base.windMps = 0;
    cfg.base.roadGrade = 0;
    cfg.accessoryPowerW = 0;
    cfg.roofDragAreaM2 = 0;
    cfg.steerAngleRad = 0.03;
    cfg.crossWindMps = 0;
    return cfg;
}

void putRoad(Table& table, vehicle::RoadCondition road) {
    table.put("road", road == vehicle::RoadCondition::Ice ? "ice" : "dry");
    table.put("road_factor_assumed", road == vehicle::RoadCondition::Ice ? 0.12 : 1.0);
    table.put("steer_rad", 0.03);
    table.put("duration_s", 2);
    table.put("step_s", 0.001);
    table.put("v0_mps", 20);
    table.put("provenance", "assumed");
}

void runCoast(Table& table, vehicle::RoadCondition road) {
    auto cfg = coastBase();
    cfg.road = road;
    putRoad(table, road);
    int steps = 0;
    std::string error;
    const auto snap = runCompleted(cfg, steps, error);
    putEndState(table, cfg, snap, steps, error);
}

vehicle::prototype::AeroCoefficients coefficients(double cx, double cy, double cz, double cmx, double cmy, double cmz) {
    vehicle::prototype::AeroCoefficients value;
    value.cx = cx;
    value.cy = cy;
    value.cz = cz;
    value.cmx = cmx;
    value.cmy = cmy;
    value.cmz = cmz;
    return value;
}

vehicle::prototype::AeroDefinition prescribed() {
    vehicle::prototype::AeroDefinition definition;
    definition.provenance = vehicle::component::Source::Assumed;
    definition.qualityProfile = "fixture_only";
    definition.sourceToBody = {1, 0, 0, 0, -1, 0, 0, 0, -1};
    definition.sourcePoint = {0.5, 0.2, -0.8};
    definition.sourceCoefficients = coefficients(-0.5, 0.1, 0.2, 0.02, -0.03, 0.04);
    definition.densityKgM3 = 1.2;
    definition.speedMps = 20;
    definition.areaM2 = 2;
    definition.lengthM = 2;
    definition.domain.speedLo = 0;
    definition.domain.speedHi = 20;
    definition.domain.betaLo = -1;
    definition.domain.betaHi = 1;
    definition.domain.heightLo = 0;
    definition.domain.heightHi = 1;
    definition.motion.sprungCgB = {0, 0, 0.5};
    definition.motion.totalCgB = {0.1, 0, 0.6};
    definition.motion.velocityAtQB = {3, 1.012, 0.208};
    definition.motion.angularVelocityB = {0.01, -0.02, 0.03};
    definition.motion.totalCgVelocityB = {2.998, 1.002, 0.19};
    definition.motion.uniformWindB = {-17, 1.012, 0.208};
    definition.querySpeedMps = 20;
    return definition;
}

void seal(vehicle::prototype::AeroDefinition& definition) {
    definition.bytes = vehicle::prototype::canonicalAeroBytes(definition);
    definition.declaredHash = vehicle::common::sha256(definition.bytes);
}

void putAeroInputs(Table& table, const vehicle::prototype::AeroDefinition& definition) {
    const auto& c = definition.sourceCoefficients;
    const auto& m = definition.motion;
    table.put("provenance", "assumed");
    table.put("quality_profile", definition.qualityProfile);
    table.put("rho_kg_m3", definition.densityKgM3);
    table.put("speed_mps", definition.speedMps);
    table.put("area_m2", definition.areaM2);
    table.put("length_m", definition.lengthM);
    table.put("cx", c.cx);
    table.put("cy", c.cy);
    table.put("cz", c.cz);
    table.put("cmx", c.cmx);
    table.put("cmy", c.cmy);
    table.put("cmz", c.cmz);
    table.put("query_speed_mps", definition.querySpeedMps);
    table.put("direct_force", definition.directForce ? 1 : 0);
    for (int i = 0; i < 9; ++i)
        table.put("r" + std::to_string(i), definition.sourceToBody[static_cast<std::size_t>(i)]);
    table.put("source_x_m", definition.sourcePoint.x);
    table.put("source_y_m", definition.sourcePoint.y);
    table.put("source_z_m", definition.sourcePoint.z);
    table.put("origin_x_m", definition.originOffsetB.x);
    table.put("origin_y_m", definition.originOffsetB.y);
    table.put("origin_z_m", definition.originOffsetB.z);
    table.put("sprung_x_m", m.sprungCgB.x);
    table.put("sprung_y_m", m.sprungCgB.y);
    table.put("sprung_z_m", m.sprungCgB.z);
    table.put("total_x_m", m.totalCgB.x);
    table.put("total_y_m", m.totalCgB.y);
    table.put("total_z_m", m.totalCgB.z);
    table.put("vq_x_mps", m.velocityAtQB.x);
    table.put("vq_y_mps", m.velocityAtQB.y);
    table.put("vq_z_mps", m.velocityAtQB.z);
    table.put("omega_x_rad_s", m.angularVelocityB.x);
    table.put("omega_y_rad_s", m.angularVelocityB.y);
    table.put("omega_z_rad_s", m.angularVelocityB.z);
    table.put("vg_x_mps", m.totalCgVelocityB.x);
    table.put("vg_y_mps", m.totalCgVelocityB.y);
    table.put("vg_z_mps", m.totalCgVelocityB.z);
    table.put("wind_x_mps", m.uniformWindB.x);
    table.put("wind_y_mps", m.uniformWindB.y);
    table.put("wind_z_mps", m.uniformWindB.z);
}

void putAeroOutputs(Table& table, const vehicle::prototype::AeroEvaluation& evaluation) {
    table.put("threw", 0);
    table.put("error", "none");
    table.put("fx_n", evaluation.forceB.x);
    table.put("fy_n", evaluation.forceB.y);
    table.put("fz_n", evaluation.forceB.z);
    table.put("mx_q_nm", evaluation.consumedMomentB.x);
    table.put("my_q_nm", evaluation.consumedMomentB.y);
    table.put("mz_q_nm", evaluation.consumedMomentB.z);
    table.put("mx_sprung_nm", evaluation.reportedMomentAtSprungCgB.x);
    table.put("my_sprung_nm", evaluation.reportedMomentAtSprungCgB.y);
    table.put("mz_sprung_nm", evaluation.reportedMomentAtSprungCgB.z);
    table.put("mx_total_nm", evaluation.reportedMomentAtTotalCgB.x);
    table.put("my_total_nm", evaluation.reportedMomentAtTotalCgB.y);
    table.put("mz_total_nm", evaluation.reportedMomentAtTotalCgB.z);
    table.put("point_x_m", evaluation.pointB.x);
    table.put("point_y_m", evaluation.pointB.y);
    table.put("point_z_m", evaluation.pointB.z);
    table.put("body_power_w", evaluation.bodyPowerW);
    table.put("air_power_w", evaluation.airReferencePowerW);
    table.put("wind_power_w", evaluation.windTranslationPowerW);
    table.put("slip_power_w", evaluation.totalCgSlipPowerW);
    table.put("scientific_validated", evaluation.scientificValidated ? 1 : 0);
    table.put("grid_qualified", evaluation.gridQualified ? 1 : 0);
    table.put("admission", evaluation.admission);
    table.put("force_applications", evaluation.forceApplications);
    table.put("moment_applications", evaluation.momentApplications);
    table.put("moment_reference", evaluation.momentReference);
}

const char* aeroCodeName(vehicle::prototype::AeroErrorCode code) {
    using vehicle::prototype::AeroErrorCode;
    switch (code) {
    case AeroErrorCode::MissingData:
        return "MissingData";
    case AeroErrorCode::MissingWrench:
        return "MissingWrench";
    case AeroErrorCode::IterationNotEstablished:
        return "IterationNotEstablished";
    case AeroErrorCode::GridUnqualified:
        return "GridUnqualified";
    case AeroErrorCode::QualityProfileUnapproved:
        return "QualityProfileUnapproved";
    case AeroErrorCode::InvalidFrame:
        return "InvalidFrame";
    case AeroErrorCode::InvalidHash:
        return "InvalidHash";
    case AeroErrorCode::OutsideDomain:
        return "OutsideDomain";
    case AeroErrorCode::UnsupportedAttitude:
        return "UnsupportedAttitude";
    case AeroErrorCode::DuplicateApplication:
        return "DuplicateApplication";
    }
    return "unknown";
}

void runAero(Table& table, vehicle::prototype::AeroDefinition definition) {
    putAeroInputs(table, definition);
    try {
        seal(definition);
        const auto evaluation = vehicle::prototype::admitPrototypeAero(definition);
        putAeroOutputs(table, evaluation);
    } catch (const vehicle::prototype::AeroError& failure) {
        table.put("threw", 1);
        table.put("error_code", aeroCodeName(failure.code()));
        table.put("error_path", failure.path());
        table.put("error", failure.what());
    } catch (const std::exception& failure) {
        table.put("threw", 1);
        table.put("error_code", "exception");
        table.put("error", failure.what());
    }
}

using vehicle::component::Parameter;
using vehicle::component::Range;
using vehicle::component::Source;
using vehicle::component::SourcePolicy;
using vehicle::component::SourceRecord;
using vehicle::component::Tensor3;
using vehicle::component::Vector3;
using vehicle::component::VehicleDefinition;

template <class T>
Parameter<T> assumedInput(VehicleDefinition& definition, const std::string& path, T value, const std::string& unit,
                          const std::string& hash, const std::string& point) {
    SourceRecord source;
    source.source = Source::Assumed;
    source.sourceReference = "inline:p7-recheck-assumed-geometry";
    source.sourceHash = hash;
    source.applicableIdentity = definition.identity;
    source.sourceVersion = "p7-1";
    source.originalUnits = unit;
    source.siUnits = unit;
    source.conversionReference = "identity SI";
    source.frame = "B";
    source.referencePoint = point;
    source.quantityDefinition = path;
    source.extractionDate = "2026-12-18";
    source.licenseStatus = "original mathematical fixture";
    source.uncertainty = "missing";
    source.domainReference = "p7-flat/1";
    const std::size_t count = [] {
        if constexpr (std::is_same_v<T, double>)
            return std::size_t{1};
        else
            return std::tuple_size_v<T>;
    }();
    source.valueRangeSI.assign(count, Range{-1e8, 1e8});
    definition.domain->ranges[path] = source.valueRangeSI;
    return {value, source};
}

VehicleDefinition geometryFixture(const std::string& hash, double aM, double bM) {
    VehicleDefinition definition;
    definition.identity = "p7-component-derivation";
    definition.configurationId = "assumed";
    definition.loadingId = "fixed-math-load";
    definition.definitionSchema = std::string(vehicle::component::definitionSchema);
    definition.geometryContract = std::string(vehicle::component::geometryContract);
    definition.massContract = std::string(vehicle::component::massContract);
    definition.domain = vehicle::component::ParameterDomain{
        "p7-flat", "1", definition.identity, definition.loadingId, SourcePolicy::Exploratory,
        "mathematical fixture only", "flat", std::array<double, 4>{0, 0, 0, 0},
        "zero steer/camber; fixed mass", "no physical vehicle validation", true, {}};
    definition.geometry.aM = assumedInput(definition, "geometry.aM", aM, "m", hash, "quantity_definition");
    definition.geometry.bM = assumedInput(definition, "geometry.bM", bM, "m", hash, "quantity_definition");
    definition.geometry.frontTrackM = assumedInput(definition, "geometry.frontTrackM", 1.6, "m", hash, "quantity_definition");
    definition.geometry.rearTrackM = assumedInput(definition, "geometry.rearTrackM", 1.5, "m", hash, "quantity_definition");
    definition.geometry.totalCgHeightM = assumedInput(definition, "geometry.totalCgHeightM", 0.55, "m", hash, "quantity_definition");
    definition.mass.sprungKg = assumedInput(definition, "mass.sprungKg", 1400.0, "kg", hash, "quantity_definition");
    definition.mass.sprungInertiaAtCgKgM2 = assumedInput(
        definition, "mass.sprungInertiaAtCgKgM2", Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", hash, "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto prefix = "wheels[" + std::to_string(i) + "].";
        auto& wheel = definition.wheels[i];
        wheel.unsprungKg = assumedInput(definition, prefix + "unsprungKg", 50.0, "kg", hash, "quantity_definition");
        wheel.loadedRadiusM = assumedInput(definition, prefix + "loadedRadiusM", 0.30, "m", hash, "quantity_definition");
        wheel.effectiveRadiusM = assumedInput(definition, prefix + "effectiveRadiusM", 0.32, "m", hash, "quantity_definition");
        wheel.unsprungCgFromCenterM =
            assumedInput(definition, prefix + "unsprungCgFromCenterM", Vector3{0, 0, 0}, "m", hash, "W_" + std::to_string(i));
        wheel.lockedInertiaAtUnsprungCgKgM2 = assumedInput(definition, prefix + "lockedInertiaAtUnsprungCgKgM2",
                                                           Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", hash, "U0_" + std::to_string(i));
        wheel.spinInertiaKgM2 = assumedInput(definition, prefix + "spinInertiaKgM2", 2.0, "kg*m^2", hash,
                                              "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return definition;
}

void runComponent(Table& table, double assertedWheelbase) {
    const std::string hash = vehicle::common::sha256("p7-recheck assumed component fixture a=1.2 b=1.5");
    auto definition = geometryFixture(hash, 1.2, 1.5);
    table.put("provenance", "assumed");
    table.put("fixture", "mathematical");
    table.put("a_m", 1.2);
    table.put("b_m", 1.5);
    table.put("asserted_wheelbase_m", assertedWheelbase);
    table.put("gravity_mps2", 9.80665);
    if (std::isfinite(assertedWheelbase))
        definition.assertions.wheelbaseM =
            assumedInput(definition, "assertions.wheelbaseM", assertedWheelbase, "m", hash, "quantity_definition");
    try {
        const vehicle::component::ComponentVehicle vehicle(definition);
        const auto& geometry = vehicle.geometry();
        const auto loads = vehicle.staticAxleLoads(9.80665);
        table.put("threw", 0);
        table.put("error", "none");
        table.put("derived_wheelbase_m", geometry.wheelbaseM.value);
        table.put("derived_front_fraction", geometry.frontStaticLoadFraction.value);
        table.put("total_mass_kg", vehicle.massProperties().totalMassKg.value);
        table.put("front_load_n", loads.frontN);
        table.put("rear_load_n", loads.rearN);
    } catch (const vehicle::component::ComponentError& failure) {
        table.put("threw", 1);
        table.put("error_code", std::string(vehicle::component::errorCodeName(failure.code())));
        table.put("error_path", failure.fieldPath());
        table.put("error", failure.what());
    } catch (const std::exception& failure) {
        table.put("threw", 1);
        table.put("error_code", "exception");
        table.put("error", failure.what());
    }
}

vehicle::tire::TireModel des032zReduction() {
    // Declaration order of tire::Parameters. Values are the assumed DES032-Z
    // reduction: shape C=1, curvature E=0, shifts 0, dfz unused, FNOMIN=1000 N.
    constexpr double values[] = {
        1, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0,
        1, 1, 0, 0, 0, 0, 0, 0, -1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1000};
    static_assert(sizeof(values) / sizeof(double) == 100);
    vehicle::tire::Parameters parameters{};
    static_assert(sizeof(parameters) == sizeof(values));
    static_assert(offsetof(vehicle::tire::Parameters, PCX1) == 0);
    static_assert(offsetof(vehicle::tire::Parameters, FNOMIN) == 99 * sizeof(double));
    std::memcpy(&parameters, values, sizeof(parameters));
    vehicle::tire::TireModel model;
    model.parameters = parameters;
    model.provenance = "assumed";
    model.sourceFrame = "contact C, assumed reduction";
    model.sourceSchema = "p7-recheck-assumed";
    return model;
}

void runTire(Table& table) {
    table.put("provenance", "assumed");
    table.put("fz_n", 1000);
    table.put("gamma_rad", 0);
    table.put("kappa", 0.02);
    table.put("alpha_rad", 0.02);
    const auto model = des032zReduction();
    table.put("layout_pdx1", model.parameters.PDX1);
    table.put("layout_pky1", model.parameters.PKY1);
    table.put("layout_pky4", model.parameters.PKY4);
    table.put("layout_fnomin", model.parameters.FNOMIN);
    try {
        const auto combined = vehicle::tire::evaluate(model, 1000, 0.02, 0.02, 0);
        const auto longitudinal = vehicle::tire::evaluate(model, 1000, 0.02, 0, 0);
        const auto lateral = vehicle::tire::evaluate(model, 1000, 0, 0.02, 0);
        table.put("threw", 0);
        table.put("error", "none");
        table.put("fx_combined_n", combined.FxN);
        table.put("fy_combined_n", combined.FyN);
        table.put("fx_long_n", longitudinal.FxN);
        table.put("fy_long_n", longitudinal.FyN);
        table.put("fx_side_n", lateral.FxN);
        table.put("fy_side_n", lateral.FyN);
    } catch (const std::exception& failure) {
        table.put("threw", 1);
        table.put("error", failure.what());
    }
}

void runPower(Table& table, vehicle::ExtendedConfig cfg) {
    table.put("provenance", "assumed");
    table.put("v0_mps", cfg.base.initialSpeedMps);
    table.put("throttle", cfg.base.throttle);
    table.put("brake", cfg.base.brake);
    table.put("drag_m2", cfg.base.dragAreaM2);
    table.put("rolling", cfg.base.rollingCoefficient);
    table.put("steer_rad", cfg.steerAngleRad);
    table.put("duration_s", cfg.base.durationS);
    table.put("step_s", cfg.base.stepS);
    table.put("accessory_w", cfg.accessoryPowerW);
    table.put("powertrain", cfg.base.powertrain == vehicle::Powertrain::Electric ? "electric" : "combustion");
    int steps = 0;
    std::string error;
    const auto snap = runCompleted(cfg, steps, error);
    putEndState(table, cfg, snap, steps, error);
}

vehicle::ExtendedConfig quietElectric(double speed, double duration, double step) {
    auto cfg = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    cfg.base.initialSpeedMps = speed;
    cfg.base.durationS = duration;
    cfg.base.stepS = step;
    cfg.base.throttle = 0;
    cfg.base.brake = 0;
    cfg.base.dragAreaM2 = 0;
    cfg.base.rollingCoefficient = 0;
    cfg.base.windMps = 0;
    cfg.base.roadGrade = 0;
    cfg.accessoryPowerW = 0;
    cfg.roofDragAreaM2 = 0;
    cfg.steerAngleRad = 0;
    cfg.crossWindMps = 0;
    return cfg;
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: p7_recheck_probe <output-directory>\n";
        return 2;
    }
    const std::filesystem::path out = argv[1];
    std::filesystem::create_directories(out);
    Table table;
    table.begin("meta", "P7", "meta", "none", "identity");
    table.put("scientific_validation", "unvalidated");
    table.put("study_identity", "not an RD72 study");
    table.put("product_baseline", "3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a");
    table.put("whole_vehicle_acceptance", "no");

    std::cerr << "p1 lateral\n";
    table.begin("p1_low_speed_step", "P1", "counterexample", "lateral::advance", "low_speed");
    oneLateralStep(table, 0.5, 0.01);
    table.begin("p1_moderate_speed_step", "P1", "normal_control", "lateral::advance", "low_speed");
    oneLateralStep(table, 5, 0.01);
    table.begin("p1_below_floor", "P1", "domain_control", "lateral::advance", "low_speed");
    belowFloor(table);

    std::cerr << "p2 coast dry\n";
    table.begin("p2_dry_coast", "P2", "normal_control", "ExtendedExperiment", "combined_friction");
    runCoast(table, vehicle::RoadCondition::Dry);
    std::cerr << "p2 coast ice\n";
    table.begin("p2_ice_coast", "P2", "counterexample", "ExtendedExperiment", "combined_friction");
    runCoast(table, vehicle::RoadCondition::Ice);
    std::cerr << "p2 zero steer\n";
    table.begin("p2_zero_steer", "P2", "normal_control", "ExtendedExperiment", "combined_friction");
    {
        auto cfg = coastBase();
        cfg.steerAngleRad = 0;
        cfg.base.durationS = 0.5;
        cfg.road = vehicle::RoadCondition::Dry;
        table.put("provenance", "assumed");
        table.put("road", "dry");
        table.put("steer_rad", 0);
        table.put("duration_s", 0.5);
        table.put("step_s", 0.001);
        table.put("v0_mps", 20);
        int steps = 0;
        std::string error;
        const auto snap = runCompleted(cfg, steps, error);
        putEndState(table, cfg, snap, steps, error);
    }
    std::cerr << "p2 tire\n";
    table.begin("p2_combined_slip", "P2", "normal_control", "tire::evaluate", "combined_friction");
    runTire(table);

    std::cerr << "p3 aero\n";
    table.begin("p3_prescribed", "P3", "normal_control", "admitPrototypeAero", "reference_point");
    runAero(table, prescribed());
    table.begin("p3_scale_split", "P3", "counterexample", "admitPrototypeAero", "aero_admission");
    {
        auto definition = prescribed();
        definition.speedMps = 40;
        runAero(table, definition);
    }
    table.begin("p3_nan_density", "P3", "domain_control", "admitPrototypeAero", "aero_admission");
    {
        auto definition = prescribed();
        definition.densityKgM3 = std::numeric_limits<double>::quiet_NaN();
        runAero(table, definition);
    }

    std::cerr << "p4 geometry\n";
    table.begin("p4_extended_identity", "P4", "counterexample", "assumedExtendedDemo", "geometry");
    {
        const auto cfg = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
        vehicle::ExtendedExperiment experiment(cfg);
        const auto snap = experiment.snapshot();
        table.put("provenance", "assumed");
        table.put("powertrain", "electric");
        putEndState(table, experiment.config(), snap, 0, "none");
        auto moving = cfg;
        moving.base.initialSpeedMps = 5;
        moving.base.durationS = 1;
        moving.base.stepS = 0.01;
        moving.base.throttle = 0;
        moving.base.dragAreaM2 = 0;
        moving.base.rollingCoefficient = 0;
        moving.accessoryPowerW = 0;
        vehicle::ExtendedExperiment stepped(moving);
        stepped.step();
        table.put("lateral_mass_after_step_kg", stepped.config().lateralAssumed.massKg);
        table.put("wheelbase_after_step_m", stepped.config().wheelbaseM);
        table.put("a_after_step_m", stepped.config().lateralAssumed.frontAxleToCgM);
        table.put("b_after_step_m", stepped.config().lateralAssumed.rearAxleToCgM);
    }
    table.begin("p4_component_consistent", "P4", "normal_control", "ComponentVehicle", "geometry");
    runComponent(table, std::numeric_limits<double>::quiet_NaN());
    table.begin("p4_component_reject", "P4", "counterexample", "ComponentVehicle", "geometry");
    runComponent(table, 2.85);

    std::cerr << "p5 trajectory\n";
    table.begin("p5_accel", "P5", "counterexample", "ExtendedExperiment", "motion_integration");
    {
        auto cfg = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
        cfg.base.initialSpeedMps = 10;
        cfg.base.durationS = 2;
        cfg.base.stepS = 0.01;
        table.put("provenance", "assumed");
        table.put("v0_mps", 10);
        table.put("throttle", cfg.base.throttle);
        table.put("drag_m2", cfg.base.dragAreaM2);
        table.put("rolling", cfg.base.rollingCoefficient);
        table.put("accessory_w", cfg.accessoryPowerW);
        table.put("duration_s", 2);
        table.put("step_s", 0.01);
        table.put("steer_rad", 0);
        runRecorded(table, out / "steps_p5_accel.tsv", cfg);
    }
    table.begin("p5_uniform", "P5", "normal_control", "ExtendedExperiment", "motion_integration");
    {
        auto cfg = quietElectric(10, 2, 0.01);
        table.put("provenance", "assumed");
        table.put("v0_mps", 10);
        table.put("throttle", 0);
        table.put("drag_m2", 0);
        table.put("rolling", 0);
        table.put("accessory_w", 0);
        table.put("duration_s", 2);
        table.put("step_s", 0.01);
        table.put("steer_rad", 0);
        runRecorded(table, out / "steps_p5_uniform.tsv", cfg);
    }

    std::cerr << "p6 power\n";
    table.begin("p6_coast", "P6", "normal_control", "ExtendedExperiment", "power_account");
    runPower(table, quietElectric(20, 0.12, 0.002));
    table.begin("p6_drive", "P6", "counterexample", "ExtendedExperiment", "power_account");
    {
        auto cfg = quietElectric(12, 0.12, 0.002);
        cfg.base.throttle = 0.35;
        cfg.base.dragAreaM2 = 0.3;
        cfg.base.rollingCoefficient = 0.008;
        runPower(table, cfg);
    }
    table.begin("p6_turn", "P6", "counterexample", "ExtendedExperiment", "power_account");
    {
        auto cfg = quietElectric(12, 0.12, 0.002);
        cfg.steerAngleRad = 0.04;
        runPower(table, cfg);
    }

    const auto destination = out / "observations.tsv";
    if (!table.write(destination)) {
        std::cerr << "could not write " << destination << '\n';
        return 1;
    }
    std::cerr << "wrote " << destination << '\n';
    return 0;
}
