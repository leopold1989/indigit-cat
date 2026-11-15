#include "vehicle/dynamic_recording.hpp"
#include "vehicle/common/io.hpp"
#include "recording_limits.hpp"
#include "dynamic_config.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>

namespace vehicle::app {
namespace {
namespace io = dynamic_io;
namespace fs = std::filesystem;
using J = io::Json;
using Phase = testing::DynamicIoPhase;
std::string utf8(const fs::path& p) {
    auto s = p.u8string();
    return {s.begin(), s.end()};
}
fs::path path(const std::string& s) {
    return fs::path(std::u8string(s.begin(), s.end()));
}
std::string read(const fs::path& p) {
    return common::readFileBounded(p, common::metadataByteLimit);
}
void write(const fs::path& p, const std::string& text, common::ScratchDirectory* owned = nullptr) {
    std::ofstream f;
    f.exceptions(std::ios::failbit | std::ios::badbit);
    if (owned)
        (void)owned->file(utf8(p.filename()));
    f.open(p, std::ios::binary | std::ios::trunc);
    f.write(text.data(), static_cast<std::streamsize>(text.size()));
    f.flush();
    f.close();
}
bool present(const fs::path& p) {
    std::error_code ec;
    const auto s = fs::symlink_status(p, ec);
    if (ec && ec != std::errc::no_such_file_or_directory && ec != std::errc::not_a_directory)
        throw fs::filesystem_error("Cannot inspect recording artifact", p, ec);
    return s.type() != fs::file_type::not_found && s.type() != fs::file_type::none;
}
fs::path suffix(fs::path p, const char* s) {
    p += s;
    return p;
}
void require(bool b, const std::string& s) {
    if (!b)
        throw std::runtime_error("dynamic recording: " + s);
}
const DynamicFuelAvailable& available(const ExtendedSnapshot& s) {
    const auto* p = std::get_if<std::shared_ptr<const DynamicFuelAvailable>>(&s.fuel);
    require(p && *p, "UnavailableFuel; no successful numeric sample");
    return **p;
}
const fuel::AvailableFuel& rate(const DynamicFuelAvailable& a) {
    const auto* f = std::get_if<fuel::AvailableFuel>(&a.endpoint.fuel);
    require(f != nullptr, "UnavailableFuel endpoint");
    return *f;
}
const char* status(RunStatus s) {
    switch (s) {
    case RunStatus::Ready:
        return "ready";
    case RunStatus::Running:
        return "running";
    case RunStatus::Paused:
        return "paused";
    case RunStatus::Completed:
        return "completed";
    case RunStatus::Failed:
        return "failed";
    }
    throw std::runtime_error("invalid run status");
}
J descriptor(const DynamicFrozenIdentity& id, const ExtendedSnapshot& s,
             DynamicEntryPoint entry = DynamicEntryPoint::Cli) {
    const auto& a = available(s);
    const auto& contract = dynamicContract(*a.configuration);
    const auto& source = *a.endpoint.operatingPoint.source;
    require(source.provenance == fuel::Provenance::Estimated &&
                source.sourceReference.starts_with("parameter-dependent numerical derivation; ") &&
                source.siUnits == "s;rad/s;N*m;K",
            "derived source contract");
    J j;
    auto str = [&](const char* k, const std::string& v) { j.object[k] = J::string(v); };
    str("csv_schema", contract.csvSchema);
    if (entry == DynamicEntryPoint::Desktop)
        str("entry_point", "desktop");
    str("model", "dynamic");
    str("model_version", contract.version);
    str("backend", dynamicBackend);
    str("backend_version", contract.version);
    str("integrator", contract.integrator);
    str("integration_identity", a.integrationIdentity());
    str("configuration_id", a.configuration->configurationId);
    str("applicable_identity", a.configuration->applicableIdentity);
    str("source_policy", "Exploratory");
    str("dynamic_config_raw_sha256", id.rawSha256);
    str("dynamic_config_canonical_sha256", id.canonicalSha256);
    str("scientific_validation", "unvalidated");
    str("port_provenance", "estimated");
    str("port_source_reference", source.sourceReference);
    str("port_units", source.siUnits);
    str("field_semantics", "SI; body X forward Y left Z up; shaft named TransmissionInput axis; rear combined axle about forward rotation; all outputs parameter-dependent numerical derivations; contact application coordinates unresolved");
    j.object["derived_port_source"] = io::encodeMetadata(source);
    j.object["fixed_vehicle_mass"] = J::flag(true);
    j.object["chemical_energy_closure_supported"] = J::flag(false);
    j.object["engine_thermal_boost_supported"] = J::flag(false);
    j.object["gear_index_applicable"] = J::flag(false);
    return j;
}
std::string sourceIds(const DynamicFuelAvailable& a, const fuel::Metadata& derived) {
    const auto& d = *a.configuration;
    const auto& r = rate(a);
    // FuelModel::evaluate's actual dependency order. Do not search by identity
    // or sort sources: equal-valued declarations can have different roles.
    std::vector<std::pair<std::string, fuel::Metadata>> expected{
        {"derived_port_source", derived}, {"fuelModel.idleSpeedRadS.source", d.fuelModel.idleSpeedRadS->source}, {"accessory.source", d.accessory.source}};
    if (r.branch == fuel::Branch::Bsfc)
        expected.emplace_back("fuelModel.bsfc.source", d.fuelModel.bsfc->source);
    else if (r.branch == fuel::Branch::DirectRate)
        expected.emplace_back("fuelModel.directRate.source", d.fuelModel.directRate->source);
    else if (r.branch == fuel::Branch::ExplicitDfco) {
        expected.emplace_back("fuelModel.dfco.source", d.fuelModel.dfco->source);
        expected.emplace_back("dfcoControl.source", d.dfcoControl->source);
    } else
        throw std::runtime_error("unsupported dynamic branch");
    require(expected.size() == r.sources.size(), "fuel source count mismatch");
    std::vector<J> ids;
    for (std::size_t i = 0; i < expected.size(); ++i) {
        require(expected[i].second == r.sources[i], "full fuel Metadata mismatch: " + expected[i].first);
        ids.push_back(J::string(expected[i].first));
    }
    return io::compact(J::list(std::move(ids)));
}
enum class CellType { Continuous,
                      Exact,
                      UInt,
                      Bool,
                      Time };
struct Column {
    std::string name;
    CellType type;
};
const std::vector<Column>& columns() {
    static const auto result = [] {
        std::vector<Column> v;
        auto add = [&](std::string_view list, CellType t) {
            std::size_t begin = 0;
            while (begin < list.size()) {
                auto end = list.find(',', begin);
                if (end == std::string_view::npos)
                    end = list.size();
                v.push_back({std::string(list.substr(begin, end - begin)), t});
                begin = end + 1;
            }
        };
        add("time_s", CellType::Time);
        add("run_status", CellType::Exact);
        add("interval_begin_s,interval_end_s", CellType::Time);
        add("generation", CellType::UInt);
        add("fuel_availability,fuel_branch,fuel_mode,fuel_reason,coverage,diagnostic_code,scientific_validation", CellType::Exact);
        add("fixed_vehicle_mass,chemical_energy_closure_supported,engine_thermal_boost_supported,gear_index_applicable", CellType::Bool);
        add("gear_index,fixed_gear_label,mechanical_direction,torque_authority,fuel_source_ids,port_provenance,port_source_reference,port_units", CellType::Exact);
        add("position_m,speed_m_s,acceleration_m_s2,world_x_m,world_y_m,heading_rad,lateral_velocity_m_s,yaw_rate_rad_s,lateral_acceleration_m_s2,steer_rad,contact_x_N,aero_x_N,normal_z_N,gravity_z_N,relative_air_m_s,density_kg_m3", CellType::Continuous);
        for (const std::string prefix : {"front", "rear"}) {
            std::vector<Column> saved;
            saved.swap(v);
            add("wheel_rad_s,wheel_angle_rad,force_x_N,normal_z_N,left_normal_z_N,right_normal_z_N,slip_ratio,slip_velocity_m_s,slip_W,tire_K,mu,drive_Nm,engine_brake_Nm,brake_Nm,rolling_Nm,heat_W,cooling_W", CellType::Continuous);
            for (auto& c : v)
                c.name = prefix + "_" + c.name;
            saved.insert(saved.end(), v.begin(), v.end());
            v.swap(saved);
        }
        add("shaft_rad_s,shaft_Nm,shaft_W,rear_port_rad_s,rear_port_Nm,rear_port_W,front_transmission_Nm,engine_map_K,engine_net_Nm,engine_W,accessory_W,transmission_loss_W,input_efficiency,reported_efficiency,fuel_rate_kg_s,initial_fuel_kg,remaining_fuel_kg,consumed_fuel_kg,accessory_J,transmission_loss_J,shaft_work_J,engine_work_J,rear_net_work_J,body_kinetic_J,wheel_kinetic_J,source_work_J,aero_work_J,slip_J,friction_brake_J,rolling_J,engine_brake_J,mechanical_residual_J,tire_heat_J,tire_cooling_J,tire_thermal_residual_J", CellType::Continuous);
        add("internal_substeps,rejected_trials,stage_evaluations", CellType::UInt);
        add("internal_interval_defined", CellType::Bool);
        add("minimum_internal_step_s,bound_v_per_s,bound_wf_per_s,bound_wr_per_s,bound_tf_per_s,bound_tr_per_s,bound_L_per_s,bound_max_step_s,bound_minimum_axle_load_N,chemical_energy_J,exhaust_energy_J,engine_thermal_energy_J", CellType::Continuous);
        return v;
    }();
    return result;
}
std::string csvCell(const std::string& s) {
    if (s.find_first_of(",\"\r\n") == std::string::npos)
        return s;
    std::string out = "\"";
    for (char c : s) {
        if (c == '"')
            out += '"';
        out += c;
    }
    return out + '"';
}
void csvRow(std::ostream& out, const std::vector<std::string>& row) {
    for (std::size_t i = 0; i < row.size(); ++i) {
        if (i)
            out << ',';
        out << csvCell(row[i]);
    }
    out << '\n';
}
std::vector<std::string> cells(const ExtendedSnapshot& s, const fuel::Metadata& derived) {
    const auto& a = available(s);
    const auto& f = rate(a);
    const auto& p = a.endpoint.mechanical;
    require(*a.endpoint.operatingPoint.source == derived, "endpoint derived source changed");
    require(p.frontTransmissionTorqueNm == 0 && !s.gearIndexApplicable && !s.engineThermalAndBoostSupported, "capability mismatch");
    const auto& m = s.motion;
    const auto& d = *a.configuration;
    std::vector<std::string> v;
    auto n = [&](double x) { v.push_back(io::exact(x)); };
    auto ns = [&](std::initializer_list<double> xs) { for (double x : xs) n(x); };
    auto u = [&](std::uint64_t x) { v.push_back(std::to_string(x)); };
    n(m.timeS);
    v.emplace_back(status(m.status));
    n(a.intervalBeginS);
    n(a.intervalEndS);
    u(a.generation);
    v.insert(v.end(), {"available", f.branch == fuel::Branch::Bsfc ? "bsfc" : f.branch == fuel::Branch::DirectRate ? "direct_rate"
                                                                                                                   : "explicit_dfco",
                       d.mode == fuel::Mode::Overrun ? "Overrun" : "FiredCoupled", "",
                       a.coverage == DynamicCoverage::NotStarted ? "not_started" : "complete_stage_quadrature",
                       "none", "unvalidated", "1", "0", "0", "0", "", d.transmission.gear.label,
                       p.direction == rwd::Direction::Drive ? "drive" : p.direction == rwd::Direction::Backdrive ? "backdrive"
                                                                                                                 : "zero",
                       p.authority == rwd::Port::TransmissionInput ? "TransmissionInput" : "RearAxleCombined",
                       sourceIds(a, derived), "estimated", derived.sourceReference, derived.siUnits});
    ns({m.positionM, m.speedMps, m.accelerationMps2, s.worldXPositionM, s.lateralPositionM, s.headingRad,
        s.lateralVelocityMps, s.yawRateRadS, s.lateralAccelerationMps2, s.steerAngleRad,
        s.axles[0].longitudinalForceN + s.axles[1].longitudinalForceN, m.aeroForceN, m.normalForceN, m.gravityForceN,
        s.relativeAirSpeedMps, s.airDensityKgM3});
    for (const auto& x : s.axles)
        ns({x.wheelSpeedRadS, x.wheelAngleRad, x.longitudinalForceN, x.normalForceN,
            x.leftNormalForceN, x.rightNormalForceN, x.slipRatio, x.slipVelocityMps, x.slipPowerW, x.tireTemperatureK,
            x.effectiveFriction, x.driveTorqueNm, x.engineBrakeTorqueNm, x.brakeTorqueNm, x.rollingTorqueNm, x.tireHeatInputW, x.tireCoolingW});
    // DES-005 review blockers: signed actual ports, never drive-only powers.
    ns({p.shaftOmegaRadS, p.shaftTorqueNm, p.shaftPowerW, p.query.actualRearWheelOmegaRadS.value, p.rearTorqueNm, p.rearPowerW,
        p.frontTransmissionTorqueNm, s.engineTemperatureK, f.engineTorqueNm, f.enginePowerW, d.accessory.powerW, p.lossPowerW});
    for (const auto& e : {p.inputEfficiency, p.reportedEfficiency})
        v.push_back(e ? io::exact(*e) : "");
    ns({f.fuelRateKgS, a.initialFuelKg, a.remainingFuelKg, a.consumedFuelKg, a.accessoryEnergyJ, a.transmissionLossJ,
        a.shaftWorkJ, a.engineWorkJ, a.rearNetWorkJ, m.kineticEnergyJ, s.wheelKineticEnergyJ, s.sourceWorkJ, s.aeroWorkJ,
        s.slipEnergyJ, s.brakeEnergyJ, s.rollingEnergyJ, s.engineBrakeEnergyJ, s.mechanicalEnergyResidualJ,
        s.tireHeatInputJ, s.tireCoolingJ, s.thermalEnergyResidualJ});
    u(s.internalSubsteps);
    u(a.rejectedTrials);
    u(a.stageEvaluations);
    v.push_back(a.generation ? "1" : "0");
    v.push_back(a.generation ? io::exact(a.minimumInternalStepS) : "");
    for (double r : a.bound.weightedRowSums)
        n(r);
    ns({a.bound.LPerS, a.bound.maxStepS, a.bound.minimumAxleLoadN});
    v.insert(v.end(), {"", "", ""});
    require(v.size() == columns().size(), "internal CSV schema binding mismatch");
    return v;
}
J manifestBase(const DynamicFrozenIdentity& id, const DynamicFuelConfig& d,
               DynamicEntryPoint entry = DynamicEntryPoint::Cli) {
    J j;
    const auto& contract = dynamicContract(d);
    auto s = [&](const char* k, const std::string& v) { j.object[k] = J::string(v); };
    s("manifest_schema", dynamicManifestSchema);
    s("entry_point", entry == DynamicEntryPoint::Cli ? "cli" : "desktop");
    s("model", "dynamic");
    s("csv_schema", contract.csvSchema);
    s("model_version", contract.version);
    j.object["options"] = J::list({J::list({J::string("--model"), J::string("dynamic")}),
                                   J::list({J::string("--dynamic-config"), J::string(id.path)})});
    j.object["step_s"] = J::number(d.chassis.base.stepS);
    s("integrator", contract.integrator);
    s("seed", "none");
    j.object["solver_threads"] = J::integer(1);
    s("parameter_provenance", "per-source");
    s("execution_status", "completed");
    s("scientific_validation", "unvalidated");
    j.object["replayable"] = J::flag(true);
    s("replay_note", "same-binary reproducibility only; hashes are not authentication");
    s("backend", dynamicBackend);
    s("backend_version", contract.version);
    s("integration_identity", dynamicIntegrationIdentity(d));
    s("source_policy", "Exploratory");
    s("applicable_identity", d.applicableIdentity);
    s("configuration_id", d.configurationId);
    s("dynamic_config_schema", io::schemaFor(d));
    s("dynamic_config_path", id.path);
    j.object["dynamic_config_raw_bytes"] = J::integer(id.rawBytes);
    s("dynamic_config_raw_sha256", id.rawSha256);
    s("dynamic_config_canonical_format", io::canonicalFormat);
    s("dynamic_config_canonical", id.canonical);
    j.object["dynamic_config_canonical_bytes"] = J::integer(id.canonicalBytes);
    s("dynamic_config_canonical_sha256", id.canonicalSha256);
    s("recording_policy", "initial-and-every-public-commit");
    s("recording_status", "complete");
    j.object["fixed_vehicle_mass"] = J::flag(true);
    j.object["chemical_energy_closure_supported"] = J::flag(false);
    j.object["engine_thermal_boost_supported"] = J::flag(false);
    j.object["gear_index_applicable"] = J::flag(false);
    return j;
}
void validateManifest(const J& j) {
    io::keys(j, {"manifest_schema", "entry_point", "model", "csv_schema", "model_version", "options", "step_s", "integrator",
                 "seed", "solver_threads", "parameter_provenance", "csv_file", "csv_bytes", "csv_sha256", "csv_rows", "execution_status",
                 "scientific_validation", "replayable", "replay_note", "backend", "backend_version", "integration_identity", "source_policy",
                 "applicable_identity", "configuration_id", "dynamic_config_schema", "dynamic_config_path", "dynamic_config_raw_bytes",
                 "dynamic_config_raw_sha256", "dynamic_config_canonical_format", "dynamic_config_canonical",
                 "dynamic_config_canonical_bytes", "dynamic_config_canonical_sha256", "recording_policy", "recording_status",
                 "fixed_vehicle_mass", "chemical_energy_closure_supported", "engine_thermal_boost_supported", "gear_index_applicable"});
    for (const auto& [k, v] : j.object) {
        if (k == "options") {
            require(v.kind == J::Kind::Array && v.array.size() == 2, "options must contain exactly model and config");
            std::map<std::string, std::string> options;
            for (const auto& pair : v.array) {
                require(pair.kind == J::Kind::Array && pair.array.size() == 2, "option pair required");
                require(options.emplace(pair.array[0].str(), pair.array[1].str()).second, "duplicate option");
            }
            require(options == std::map<std::string, std::string>{{"--model", "dynamic"}, {"--dynamic-config", j.at("dynamic_config_path").str()}}, "SourceIdentityMismatch: options/path contradiction");
        } else if (k == "step_s")
            require(v.real() > 0, "step must be positive");
        else if (k == "solver_threads")
            require(v.uint64() == 1, "MixedIdentityContract: single-owner solver_threads must be 1");
        else if (k == "csv_bytes" || k == "csv_rows" || k == "dynamic_config_raw_bytes" || k == "dynamic_config_canonical_bytes")
            (void)v.uint64();
        else if (k == "replayable" || k == "fixed_vehicle_mass")
            require(v.bit(), "required capability true");
        else if (k == "chemical_energy_closure_supported" || k == "engine_thermal_boost_supported" || k == "gear_index_applicable")
            require(!v.bit(), "unsupported capability must be false");
        else
            (void)v.str();
    }
    for (const char* k : {"csv_sha256", "dynamic_config_raw_sha256", "dynamic_config_canonical_sha256"}) {
        const auto s = j.at(k).str();
        require(s.size() == 64 && s.find_first_not_of("0123456789abcdef") == std::string::npos, "invalid SHA256");
    }
    auto csv = path(j.at("csv_file").str());
    require(!csv.empty() && !csv.has_parent_path() && csv != "." && csv != "..", "CSV must be bare file name");
    require(path(j.at("dynamic_config_path").str()).is_absolute(), "config path must be absolute");
    require(j.at("entry_point").str() == "cli" || j.at("entry_point").str() == "desktop", "unknown entry_point");
    const auto& contract = identity::validate(j.at("model").str(), j.at("model_version").str(), j.at("csv_schema").str(),
                                              j.at("manifest_schema").str(), j.at("integrator").str());
    identity::match("model", j.at("model").str(), identity::dynamic.model);
    identity::match("backend", j.at("backend").str(), dynamicBackend);
    identity::match("backend_version", j.at("backend_version").str(), contract.version);
    // identity::current stores Contract copies, so compare the frozen version, not the address.
    const bool direct = std::string_view(contract.version) == std::string_view(identity::dynamicRate.version);
    identity::match("integration_identity", j.at("integration_identity").str(), direct ? identity::dynamicRateIntegration : identity::dynamicIntegration);
}
bool samePath(const fs::path& a, const fs::path& b) {
    if (fs::weakly_canonical(a) == fs::weakly_canonical(b))
        return true;
    return fs::exists(a) && fs::exists(b) && fs::equivalent(a, b);
}
struct Table {
    std::string descriptor, configuration;
    std::vector<std::vector<std::string>> rows;
};
Table table(const fs::path& p) {
    auto bytes = common::readFileBounded(p, common::tableByteLimit, common::csvLineByteLimit);
    std::istringstream pre(bytes);
    Table t;
    require(bool(std::getline(pre, t.descriptor)) && bool(std::getline(pre, t.configuration)), "missing CSV preamble");
    auto offset = static_cast<std::size_t>(pre.tellg());
    std::vector<std::vector<std::string>> records;
    std::vector<std::string> row;
    std::string cell;
    bool quoted = false, closed = false, start = true;
    for (std::size_t i = offset; i < bytes.size(); ++i) {
        char c = bytes[i];
        if (quoted) {
            if (c == '"') {
                if (i + 1 < bytes.size() && bytes[i + 1] == '"') {
                    cell += '"';
                    ++i;
                } else {
                    quoted = false;
                    closed = true;
                }
            } else
                cell += c;
        } else if (c == ',' || c == '\n') {
            require(row.size() < columns().size(), "CSV column limit exceeded");
            row.push_back(cell);
            cell.clear();
            start = true;
            closed = false;
            if (c == '\n') {
                require(records.size() <= common::replayRowLimit, "CSV replay row limit exceeded");
                records.push_back(std::move(row));
                row.clear();
            }
        } else if (start && c == '"') {
            quoted = true;
            start = false;
        } else {
            require(!closed && c != '"' && c != '\r', "invalid CSV quoting/line ending");
            cell += c;
            start = false;
        }
    }
    require(!quoted && row.empty() && cell.empty() && start, "unterminated CSV record");
    require(!records.empty(), "CSV header missing");
    std::vector<std::string> header;
    for (const auto& c : columns())
        header.push_back(c.name);
    require(records.front() == header, "CSV header mismatch");
    records.erase(records.begin());
    for (const auto& r : records)
        require(r.size() == header.size(), "CSV row width mismatch");
    t.rows = std::move(records);
    return t;
}
} // namespace
std::string dynamicRecordingHeader(const DynamicFrozenIdentity& id, const ExtendedSnapshot& initial) {
    require(sha256(id.canonical) == id.canonicalSha256, "frozen canonical bytes changed");
    std::ostringstream out;
    out << "# descriptor=" << io::compact(descriptor(id, initial, DynamicEntryPoint::Desktop))
        << "\n# configuration=" << id.canonical.substr(0, id.canonical.size() - 1) << '\n';
    std::vector<std::string> names;
    for (const auto& c : columns())
        names.push_back(c.name);
    csvRow(out, names);
    return out.str();
}
std::string dynamicRecordingColumns() {
    std::vector<J> result;
    for (const auto& c : columns()) {
        const char* type = nullptr;
        switch (c.type) {
        case CellType::Continuous:
            type = "number";
            break;
        case CellType::Exact:
            type = "text";
            break;
        case CellType::UInt:
            type = "uint";
            break;
        case CellType::Bool:
            type = "bool";
            break;
        case CellType::Time:
            type = "time";
            break;
        }
        const bool optional = c.name == "input_efficiency" || c.name == "reported_efficiency" ||
                              c.name == "minimum_internal_step_s" || c.name == "chemical_energy_J" ||
                              c.name == "exhaust_energy_J" || c.name == "engine_thermal_energy_J";
        J item;
        item.object["name"] = J::string(c.name);
        item.object["type"] = J::string(type);
        item.object["optional"] = J::flag(optional);
        result.push_back(std::move(item));
    }
    return io::compact(J::list(std::move(result)));
}
std::string dynamicRecordingRow(const ExtendedSnapshot& snapshot) {
    const auto& a = available(snapshot);
    std::ostringstream out;
    // Preserve the actual accepted native status. Qt's pre-pause Running label
    // does not exist in a WorkbenchSession manual-step record; never infer it.
    csvRow(out, cells(snapshot, *a.endpoint.operatingPoint.source));
    return out.str();
}
std::string dynamicRecordingManifest(const DynamicFrozenIdentity& id, const ExtendedSnapshot& snapshot) {
    auto result = manifestBase(id, *available(snapshot).configuration, DynamicEntryPoint::Desktop);
    result.object["csv_file"] = J::string("");
    result.object["csv_bytes"] = J::integer(0);
    result.object["csv_sha256"] = J::string("");
    result.object["csv_rows"] = J::integer(available(snapshot).generation + 1);
    return io::compact(result);
}

struct PreparedDynamicRun::Impl {
    ExtendedExperiment experiment;
    const DynamicFrozenIdentity id;
    const J description;
    const fuel::Metadata derived;
    bool used = false;
    Impl(DynamicFuelConfig c, DynamicFrozenIdentity identity)
        : experiment(std::move(c)), id(std::move(identity)), description(descriptor(id, experiment.snapshot())),
          derived(*available(experiment.snapshot()).endpoint.operatingPoint.source) {}
};
PreparedDynamicRun::PreparedDynamicRun(std::unique_ptr<Impl> p)
    : impl_(std::move(p)) {}
PreparedDynamicRun::PreparedDynamicRun(PreparedDynamicRun&&) noexcept = default;
PreparedDynamicRun& PreparedDynamicRun::operator=(PreparedDynamicRun&&) noexcept = default;
PreparedDynamicRun::~PreparedDynamicRun() = default;
const DynamicFrozenIdentity& PreparedDynamicRun::identity() const {
    require(bool(impl_), "moved preparation");
    return impl_->id;
}
const DynamicFuelConfig& PreparedDynamicRun::configuration() const {
    require(bool(impl_), "moved preparation");
    return impl_->experiment.dynamicConfig();
}
PreparedDynamicRun prepareDynamic(const fs::path& input) {
    try {
        require(!input.empty(), "empty config path");
        auto absolute = input;
#ifdef _WIN32
        // MinGW treats the extended namespace as relative. Normalize the ordinary
        // spelling for frozen identity, then extend only the actual I/O path.
        const auto& supplied = input.native();
        if (supplied.starts_with(L"\\\\?\\UNC\\"))
            absolute = fs::path(L"\\\\" + supplied.substr(8));
        else if (supplied.starts_with(L"\\\\?\\"))
            absolute = fs::path(supplied.substr(4));
#endif
        absolute = fs::absolute(absolute).lexically_normal();
        auto readable = absolute;
#ifdef _WIN32
        readable.make_preferred();
        const auto& native = readable.native();
        if (native.size() >= 260)
            readable = fs::path(native.starts_with(L"\\\\") ? L"\\\\?\\UNC\\" + native.substr(2) : L"\\\\?\\" + native);
#endif
        const auto raw = read(readable); // exactly one read, hash and parse this buffer
        auto c = io::decodeConfig(io::parse(raw));
        const auto canonical = io::compact(io::encodeConfig(c)) + "\n";
        DynamicFrozenIdentity id{utf8(absolute), sha256(raw), canonical, sha256(canonical), raw.size(), canonical.size()};
        auto prepared = PreparedDynamicRun(std::make_unique<PreparedDynamicRun::Impl>(std::move(c), std::move(id)));
        require(io::compact(io::encodeConfig(prepared.configuration())) + "\n" == prepared.identity().canonical, "actual frozen config mismatch");
        return prepared;
    } catch (const std::exception& e) {
        throw std::invalid_argument("prepareDynamic: " + std::string(e.what()));
    }
}
struct DynamicRecorder {
    static RunSummary run(PreparedDynamicRun& prepared, const fs::path& output, const testing::DynamicIoHook& hook, bool seal,
                          common::ScratchDirectory* owned = nullptr, DynamicEntryPoint entry = DynamicEntryPoint::Cli,
                          const std::vector<ExtendedSnapshot>* journal = nullptr) {
        require(bool(prepared.impl_) && (journal || !prepared.impl_->used), "preparation already consumed/moved");
        require(entry == DynamicEntryPoint::Cli || entry == DynamicEntryPoint::Desktop, "unknown entry point");
        auto& p = *prepared.impl_;
        p.used = true;
        auto& e = p.experiment;
        std::size_t index = 0;
        const auto current = [&] { return journal ? journal->at(index) : e.snapshot(); };
        if (journal) {
            require(!journal->empty() && journal->back().motion.status == RunStatus::Completed, "incomplete journal");
            for (std::size_t i = 0; i < journal->size(); ++i) {
                const auto& s = journal->at(i);
                const auto& a = available(s);
                require(a.configuration.get() == available(e.snapshot()).configuration.get() &&
                            a.generation == i && s.motion.timeS == std::min(i * e.dynamicConfig().chassis.base.stepS, e.dynamicConfig().chassis.base.durationS),
                        "journal frozen configuration/generation/time mismatch");
                require(s.motion.status == (i == 0 ? RunStatus::Ready : i + 1 == journal->size() ? RunStatus::Completed
                                                                                                 : RunStatus::Running),
                        "journal accepted status mismatch");
            }
            require(available(journal->back()).generation == available(e.snapshot()).generation &&
                        journal->back().motion.timeS == e.dynamicConfig().chassis.base.durationS,
                    "journal endpoint mismatch");
        }
        const auto csv = fs::absolute(output).lexically_normal();
        const auto partial = suffix(csv, ".partial"), manifest = manifestPathFor(csv),
                   manifestPartial = suffix(manifest, ".partial"), lock = suffix(csv, ".recording-lock"), failure = suffix(csv, ".failure.json");
        // Checks precede ownership; never delete/rewrite any pre-existing artifact.
        require(!output.empty(), "empty output");
        for (const auto& target : {csv, partial, manifest, manifestPartial, lock, failure}) {
            require(!samePath(path(p.id.path), target), "configuration/output path conflict");
            require(!present(target), "refusing existing recording artifact: " + utf8(target));
        }
        bool acquired = false;
        struct Unlock {
            const fs::path& p;
            const bool& acquired;
            ~Unlock() {
                if (acquired) {
                    std::error_code ec;
                    fs::remove(p, ec);
                }
            }
        } unlock{lock, acquired}; // no allocating copy after ownership acquisition
        try {
            acquired = fs::create_directory(lock);
        } catch (const std::exception& original) {
            // No reservation was created (e.g. missing/unwritable parent).
            // Best-effort diagnostic has no success-shaped fuel fields.
            J diagnostic;
            diagnostic.object["failure_schema"] = J::string("dynamic-recording-failure-1");
            diagnostic.object["reason"] = J::string(original.what());
            diagnostic.object["execution_status"] = J::string(status(e.snapshot().motion.status));
            diagnostic.object["recording_status"] = J::string("failed");
            diagnostic.object["lastAccepted"] = J::integer(available(e.snapshot()).generation);
            diagnostic.object["lastRecorded"] = J::string("not_started");
            diagnostic.object["scientific_validation"] = J::string("unvalidated");
            try {
                require(!present(failure), "failure artifact appeared");
                write(failure, io::compact(diagnostic) + "\n", owned);
            } catch (const std::exception& secondary) {
                std::cerr << "Dynamic recording failure: " << original.what()
                          << "\nFailure diagnostic write also failed: " << secondary.what() << '\n';
            }
            throw std::runtime_error("dynamic recording lock failed: " + std::string(original.what()));
        }
        require(acquired, "cannot acquire recording lock; another owner won the reservation");
        // Recheck after reservation: a previous owner may have finished or
        // failed between the optimistic preflight and create_directory.
        for (const auto& target : {csv, partial, manifest, manifestPartial, failure})
            require(!present(target), "recording artifact appeared before reservation: " + utf8(target));
        std::uint64_t rows = 0, lastRecorded = 0;
        bool recordedInitial = false, solverComplete = journal != nullptr;
        std::ofstream stream;
        auto invoke = [&](Phase phase) { if (hook) hook(phase,available(current()).generation); };
        try {
            stream.exceptions(std::ios::failbit | std::ios::badbit);
            if (owned)
                (void)owned->file(utf8(partial.filename()));
            stream.open(partial, std::ios::binary | std::ios::trunc);
            stream << "# descriptor=" << io::compact(entry == DynamicEntryPoint::Cli ? p.description : descriptor(p.id, current(), entry)) << "\n# configuration=" << p.id.canonical.substr(0, p.id.canonical.size() - 1) << '\n';
            std::vector<std::string> header;
            for (const auto& c : columns())
                header.push_back(c.name);
            csvRow(stream, header);
            auto record = [&](Phase phase) {
                invoke(phase);
                auto snapshot = current();
                csvRow(stream, cells(snapshot, p.derived));
                // Per-row flush makes lastRecorded an observable successful I/O
                // boundary, not merely a buffered ostream acceptance.
                stream.flush();
                lastRecorded = available(snapshot).generation;
                recordedInitial = true;
                ++rows;
            };
            record(Phase::InitialWrite);
            if (!journal)
                e.start();
            while (current().motion.status != RunStatus::Completed) {
                if (journal)
                    ++index;
                else
                    e.step();
                record(Phase::AcceptedWrite); // synchronous backpressure
            }
            solverComplete = true;
            invoke(Phase::Flush);
            stream.flush();
            invoke(Phase::Close);
            stream.close();
            invoke(Phase::Hash);
            auto hash = sha256File(partial);
            auto size = fs::file_size(partial);
            auto m = manifestBase(p.id, e.dynamicConfig(), entry);
            m.object["csv_file"] = J::string(utf8(csv.filename()));
            m.object["csv_bytes"] = J::integer(size);
            m.object["csv_sha256"] = J::string(hash);
            m.object["csv_rows"] = J::integer(rows);
            validateManifest(m);
            if (seal) {
                invoke(Phase::ManifestWrite);
                write(manifestPartial, io::compact(m) + "\n");
            }
            require(!present(csv), "CSV appeared during recording");
            if (owned)
                (void)owned->file(utf8(csv.filename()));
            fs::rename(partial, csv);
            if (seal) {
                invoke(Phase::ManifestPublish);
                require(!present(manifest), "manifest appeared during recording");
                fs::rename(manifestPartial, manifest); // final success marker published last
            }
            const auto s = e.snapshot();
            return {available(s).generation, s.motion.timeS, s.motion.speedMps, e.dynamicConfig().chassis.base.stepS};
        } catch (const std::exception& original) {
            const std::string reason = original.what();
            J f;
            f.object["failure_schema"] = J::string("dynamic-recording-failure-1");
            f.object["reason"] = J::string(reason);
            f.object["execution_status"] = J::string(solverComplete ? "completed" : status(e.snapshot().motion.status));
            f.object["recording_status"] = J::string("failed");
            f.object["lastAccepted"] = J::integer(available(e.snapshot()).generation);
            f.object["lastRecorded"] = recordedInitial ? J::integer(lastRecorded) : J::string("not_started");
            f.object["scientific_validation"] = J::string("unvalidated");
            try {
                invoke(Phase::FailureWrite);
                require(!present(failure), "failure artifact appeared");
                write(failure, io::compact(f) + "\n", owned);
            } catch (const std::exception& diagnostic) {
                std::cerr << "Dynamic recording failure: " << reason << "\nFailure diagnostic write also failed: " << diagnostic.what() << '\n';
            }
            throw std::runtime_error("dynamic recording failed: " + reason);
        }
    }
};
RunSummary runDynamicToCsv(PreparedDynamicRun& p, const fs::path& out, DynamicEntryPoint entry) {
    return DynamicRecorder::run(p, out, {}, true, nullptr, entry);
}
RunSummary testing::runDynamicToCsv(PreparedDynamicRun& p, const fs::path& out, const DynamicIoHook& h) {
    return DynamicRecorder::run(p, out, h, true);
}
struct DynamicInteractiveSession::Impl {
    PreparedDynamicRun prepared;
    const std::size_t capacity;
    std::vector<ExtendedSnapshot> journal;
    ExtendedSnapshot accepted;
    bool failed = false, recordingFailed = false;
    std::string diagnostic;
    testing::DynamicJournalHook hook;
    Impl(PreparedDynamicRun&& p, std::size_t c, testing::DynamicJournalHook h)
        : prepared(std::move(p)), capacity(c), hook(std::move(h)) {
        require(bool(prepared.impl_) && !prepared.impl_->used, "preparation already consumed/moved");
        require(capacity > 0, "session recording capacity zero");
        accepted = prepared.impl_->experiment.snapshot();
        record(); // Allocation failure aborts atomic import.
        prepared.impl_->used = true;
    }
    void record() {
        require(journal.size() < capacity, "session recording capacity exhausted; last accepted step retained");
        if (hook)
            hook(available(accepted).generation);
        journal.push_back(accepted);
    }
    void fail(const std::exception& e, bool recording) {
        failed = true;
        recordingFailed = recording;
        diagnostic = e.what();
        if (prepared.impl_->experiment.snapshot().motion.status == RunStatus::Running)
            prepared.impl_->experiment.pause();
    }
};
DynamicInteractiveSession::DynamicInteractiveSession(PreparedDynamicRun&& p, std::size_t c)
    : DynamicInteractiveSession(std::move(p), c, {}) {}
DynamicInteractiveSession::DynamicInteractiveSession(PreparedDynamicRun&& p, std::size_t c,
                                                     const testing::DynamicJournalHook& h)
    : impl_(std::make_unique<Impl>(std::move(p), c, h)) {}
DynamicInteractiveSession::~DynamicInteractiveSession() = default;
const DynamicFuelConfig& DynamicInteractiveSession::configuration() const {
    return impl_->prepared.configuration();
}
const DynamicFrozenIdentity& DynamicInteractiveSession::identity() const {
    return impl_->prepared.identity();
}
DynamicSessionState DynamicInteractiveSession::state() const {
    auto snapshot = impl_->prepared.impl_->experiment.snapshot();
    const auto accepted = available(snapshot).generation == available(impl_->accepted).generation
                              ? impl_->accepted
                              : snapshot; // A post-commit snapshot allocation failure cannot roll back physics.
    if (impl_->failed)
        snapshot.motion.status = RunStatus::Failed;
    return {snapshot, accepted,
            impl_->journal.empty() ? std::nullopt : std::optional(impl_->journal.back()),
            impl_->journal.size(), impl_->recordingFailed,
            !impl_->failed && snapshot.motion.status == RunStatus::Completed &&
                impl_->journal.size() == available(impl_->accepted).generation + 1,
            impl_->diagnostic};
}
void DynamicInteractiveSession::start() {
    require(!impl_->failed, "failed session requires reset");
    impl_->prepared.impl_->experiment.start();
}
void DynamicInteractiveSession::pause() {
    require(!impl_->failed, "failed session requires reset");
    auto& e = impl_->prepared.impl_->experiment;
    if (e.snapshot().motion.status == RunStatus::Running)
        e.pause();
}
void DynamicInteractiveSession::step() {
    require(!impl_->failed, "failed session cannot step");
    auto& e = impl_->prepared.impl_->experiment;
    if (e.snapshot().motion.status == RunStatus::Completed)
        return;
    const bool manual = e.snapshot().motion.status != RunStatus::Running;
    bool recording = false;
    try {
        if (manual)
            e.start();
        e.step();
        recording = true;
        impl_->accepted = e.snapshot();
        impl_->record();
        recording = false;
        if (manual && e.snapshot().motion.status != RunStatus::Completed)
            e.pause(); // Journal contains the true pre-pause accepted status.
    } catch (const std::exception& error) {
        impl_->fail(error, recording);
    }
}
void DynamicInteractiveSession::reset() {
    auto& e = impl_->prepared.impl_->experiment;
    require(e.snapshot().motion.status != RunStatus::Running, "reset requires stable non-running boundary");
    bool recording = false;
    try {
        e.reset(); // Same domain object and frozen inputs, never reread path.
        impl_->accepted = e.snapshot();
        impl_->journal.clear();
        impl_->failed = impl_->recordingFailed = false;
        impl_->diagnostic.clear();
        recording = true;
        impl_->record();
    } catch (const std::exception& error) {
        impl_->fail(error, recording);
    }
}
RunSummary DynamicInteractiveSession::exportCompleted(const fs::path& out, DynamicEntryPoint entry) {
    return exportCompleted(out, entry, {});
}
RunSummary DynamicInteractiveSession::exportCompleted(const fs::path& out, DynamicEntryPoint entry,
                                                      const testing::DynamicIoHook& hook) {
    require(state().recordingComplete, "dynamic export requires Completed and complete accepted recording");
    return DynamicRecorder::run(impl_->prepared, out, hook, true, nullptr, entry, &impl_->journal);
}
ReplayResult replayDynamic(const fs::path& manifestPath) {
    const auto m = io::parse(read(manifestPath));
    validateManifest(m);
    ReplayResult result;
    const auto csv = manifestPath.parent_path() / path(m.at("csv_file").str());
    require(fs::file_size(csv) <= common::tableByteLimit, "CSV replay byte limit exceeded");
    result.hashMatches = fs::file_size(csv) == m.at("csv_bytes").uint64() && sha256File(csv) == m.at("csv_sha256").str();
    if (!result.hashMatches)
        return result;
    auto prepared = prepareDynamic(path(m.at("dynamic_config_path").str())); // required original, no fallback
    const auto entry = m.at("entry_point").str() == "cli" ? DynamicEntryPoint::Cli : DynamicEntryPoint::Desktop;
    const auto expected = manifestBase(prepared.identity(), prepared.configuration(), entry);
    for (const auto& [k, v] : expected.object) {
        if (k == "options")
            continue; // validated complete pair set, order immaterial
        const bool equal = k == "step_s" ? m.at(k).real() == v.real() : io::compact(m.at(k)) == io::compact(v);
        const bool source = k.starts_with("dynamic_config_") || k == "configuration_id" ||
                            k == "source_policy" || k == "applicable_identity";
        require(equal, std::string(source ? "SourceIdentityMismatch: " : "MixedIdentityContract: ") + k);
    }
    const auto& canonical = prepared.identity().canonical;
    const auto& embedded = m.at("dynamic_config_canonical").str();
    require(embedded == canonical && sha256(embedded) == m.at("dynamic_config_canonical_sha256").str() &&
                embedded.size() == m.at("dynamic_config_canonical_bytes").uint64(),
            "SourceIdentityMismatch: canonical hash/bytes mismatch");
    require(io::compact(io::encodeConfig(io::decodeConfig(io::parse(embedded)))) + "\n" == embedded, "noncanonical snapshot");
    const auto original = table(csv);
    const auto& config = prepared.configuration().chassis.base;
    checkReplayBudget(config.durationS, config.stepS, original.rows.size());
    require(original.rows.size() == m.at("csv_rows").uint64(), "CSV manifest row count mismatch");
    common::ScratchDirectory scratch;
    const auto temporary = scratch.path() / "recomputed.csv";
    DynamicRecorder::run(prepared, temporary, {}, false, &scratch, entry); // same writer, no completed manifest
    const auto recomputed = table(temporary);
    result.rows = original.rows.size();
    result.structureMatches = original.descriptor == recomputed.descriptor && original.configuration == recomputed.configuration &&
                              original.rows.size() == recomputed.rows.size() && original.rows.size() == m.at("csv_rows").uint64();
    if (!result.structureMatches)
        return result;
    for (std::size_t c = 0; c < columns().size(); ++c) {
        const auto type = columns()[c].type;
        double scale = 0;
        if (type == CellType::Continuous)
            for (const auto& r : original.rows)
                if (!r[c].empty())
                    scale = std::max(scale, std::abs(io::parse(r[c]).real()));
        if (scale == 0)
            scale = 1;
        for (std::size_t r = 0; r < original.rows.size(); ++r) {
            const auto& a = original.rows[r][c];
            const auto& b = recomputed.rows[r][c];
            if (a.empty() || b.empty()) {
                if (a != b) {
                    result.structureMatches = false;
                    return result;
                }
                continue;
            }
            if (type == CellType::UInt) {
                (void)io::parse(a).uint64();
                (void)io::parse(b).uint64();
            }
            if (type == CellType::Bool)
                require(a == "0" || a == "1", "invalid CSV boolean");
            if (type == CellType::Continuous) {
                const double ref = io::parse(a).real(), value = io::parse(b).real();
                const double diff = std::abs(value - ref) / std::max(std::abs(ref), scale);
                if (diff > result.maxNormalizedDifference) {
                    result.maxNormalizedDifference = diff;
                    result.worstColumn = columns()[c].name;
                }
            } else {
                const bool equal = type == CellType::Time ? io::parse(a).real() == io::parse(b).real() : a == b;
                if (!equal) {
                    result.structureMatches = false;
                    result.worstColumn = columns()[c].name;
                    return result;
                }
            }
        }
    }
    result.passed = result.maxNormalizedDifference <= replayTolerance;
    return result;
}
} // namespace vehicle::app
