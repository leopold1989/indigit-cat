#include "vehicle/dynamic_recording.hpp"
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
    std::ifstream f(p, std::ios::binary);
    if (!f)
        throw std::runtime_error("Cannot open " + utf8(p));
    std::string s((std::istreambuf_iterator<char>(f)), {});
    if (f.bad())
        throw std::runtime_error("Read failed: " + utf8(p));
    return s;
}
void write(const fs::path& p, const std::string& text, std::vector<fs::path>* owned = nullptr) {
    std::ofstream f;
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f.open(p, std::ios::binary | std::ios::trunc);
    if (owned)
        owned->push_back(p);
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
J descriptor(const DynamicFrozenIdentity& id, const ExtendedSnapshot& s) {
    const auto& a = available(s);
    const auto& source = *a.endpoint.operatingPoint.source;
    require(source.provenance == fuel::Provenance::Estimated &&
                source.sourceReference.starts_with("parameter-dependent numerical derivation; ") &&
                source.siUnits == "s;rad/s;N*m;K",
            "derived source contract");
    J j;
    auto str = [&](const char* k, const std::string& v) { j.object[k] = J::string(v); };
    str("csv_schema", dynamicCsvSchema);
    str("model", "dynamic");
    str("model_version", dynamicFuelModelVersion);
    str("backend", dynamicBackend);
    str("backend_version", dynamicFuelModelVersion);
    str("integrator", dynamicIntegrator);
    str("integration_identity", a.integrationIdentity);
    str("configuration_id", a.configuration->configurationId);
    str("applicable_identity", io::syntheticIdentity);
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
    v.insert(v.end(), {"available", f.branch == fuel::Branch::Bsfc ? "bsfc" : "explicit_dfco",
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
J manifestBase(const DynamicFrozenIdentity& id, const DynamicFuelConfig& d) {
    J j;
    auto s = [&](const char* k, const std::string& v) { j.object[k] = J::string(v); };
    s("manifest_schema", dynamicManifestSchema);
    s("entry_point", "cli");
    s("model", "dynamic");
    s("csv_schema", dynamicCsvSchema);
    s("model_version", dynamicFuelModelVersion);
    j.object["options"] = J::list({J::list({J::string("--model"), J::string("dynamic")}),
                                   J::list({J::string("--dynamic-config"), J::string(id.path)})});
    j.object["step_s"] = J::number(d.chassis.base.stepS);
    s("integrator", dynamicIntegrator);
    s("seed", "none");
    j.object["solver_threads"] = J::integer(1);
    s("parameter_provenance", "per-source");
    s("execution_status", "completed");
    s("scientific_validation", "unvalidated");
    j.object["replayable"] = J::flag(true);
    s("replay_note", "same-binary reproducibility only; hashes are not authentication");
    s("backend", dynamicBackend);
    s("backend_version", dynamicFuelModelVersion);
    s("integration_identity", DynamicFuelAvailable::integrationIdentity);
    s("source_policy", "Exploratory");
    s("applicable_identity", io::syntheticIdentity);
    s("configuration_id", d.configurationId);
    s("dynamic_config_schema", io::configSchema);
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
            require(options == std::map<std::string, std::string>{{"--model", "dynamic"}, {"--dynamic-config", j.at("dynamic_config_path").str()}}, "options/path contradiction");
        } else if (k == "step_s")
            require(v.real() > 0, "step must be positive");
        else if (k == "solver_threads")
            require(v.uint64() == 1, "single-owner solver_threads must be 1");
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
    auto bytes = read(p);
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
            row.push_back(cell);
            cell.clear();
            start = true;
            closed = false;
            if (c == '\n') {
                records.push_back(row);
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
PreparedDynamicRun::PreparedDynamicRun(std::unique_ptr<Impl> p) : impl_(std::move(p)) {}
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
        auto absolute = fs::absolute(input).lexically_normal();
        const auto raw = read(absolute); // exactly one read, hash and parse this buffer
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
                          std::vector<fs::path>* owned = nullptr) {
        require(bool(prepared.impl_) && !prepared.impl_->used, "preparation already consumed/moved");
        auto& p = *prepared.impl_;
        p.used = true;
        auto& e = p.experiment;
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
        try {
            acquired = fs::create_directory(lock);
        } catch (const std::exception& original) {
            // No reservation was created (e.g. missing/unwritable parent).
            // Best-effort diagnostic has no success-shaped fuel fields.
            J diagnostic;
            diagnostic.object["failure_schema"] = J::string("dynamic-recording-failure-1");
            diagnostic.object["reason"] = J::string(original.what());
            diagnostic.object["execution_status"] = J::string("ready");
            diagnostic.object["recording_status"] = J::string("failed");
            diagnostic.object["lastAccepted"] = J::integer(0);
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
        struct Unlock {
            fs::path p;
            ~Unlock() {
                std::error_code ec;
                fs::remove(p, ec);
            }
        } unlock{lock};
        // Recheck after reservation: a previous owner may have finished or
        // failed between the optimistic preflight and create_directory.
        for (const auto& target : {csv, partial, manifest, manifestPartial, failure})
            require(!present(target), "recording artifact appeared before reservation: " + utf8(target));
        std::uint64_t rows = 0, lastRecorded = 0;
        bool recordedInitial = false, solverComplete = false;
        std::ofstream stream;
        auto invoke = [&](Phase phase) { if (hook) hook(phase,available(e.snapshot()).generation); };
        try {
            stream.exceptions(std::ios::failbit | std::ios::badbit);
            stream.open(partial, std::ios::binary | std::ios::trunc);
            if (owned)
                owned->push_back(partial);
            stream << "# descriptor=" << io::compact(p.description) << "\n# configuration=" << p.id.canonical.substr(0, p.id.canonical.size() - 1) << '\n';
            std::vector<std::string> header;
            for (const auto& c : columns())
                header.push_back(c.name);
            csvRow(stream, header);
            auto record = [&](Phase phase) {
                invoke(phase);
                auto snapshot = e.snapshot();
                csvRow(stream, cells(snapshot, p.derived));
                // Per-row flush makes lastRecorded an observable successful I/O
                // boundary, not merely a buffered ostream acceptance.
                stream.flush();
                lastRecorded = available(snapshot).generation;
                recordedInitial = true;
                ++rows;
            };
            record(Phase::InitialWrite);
            e.start();
            while (e.snapshot().motion.status != RunStatus::Completed) {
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
            auto m = manifestBase(p.id, e.dynamicConfig());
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
            fs::rename(partial, csv);
            if (owned)
                *std::find(owned->begin(), owned->end(), partial) = csv;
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
RunSummary runDynamicToCsv(PreparedDynamicRun& p, const fs::path& out) {
    return DynamicRecorder::run(p, out, {}, true);
}
RunSummary testing::runDynamicToCsv(PreparedDynamicRun& p, const fs::path& out, const DynamicIoHook& h) {
    return DynamicRecorder::run(p, out, h, true);
}
ReplayResult replayDynamic(const fs::path& manifestPath) {
    const auto m = io::parse(read(manifestPath));
    validateManifest(m);
    ReplayResult result;
    const auto csv = manifestPath.parent_path() / path(m.at("csv_file").str());
    result.hashMatches = fs::file_size(csv) == m.at("csv_bytes").uint64() && sha256File(csv) == m.at("csv_sha256").str();
    if (!result.hashMatches)
        return result;
    auto prepared = prepareDynamic(path(m.at("dynamic_config_path").str())); // required original, no fallback
    const auto expected = manifestBase(prepared.identity(), prepared.configuration());
    for (const auto& [k, v] : expected.object) {
        if (k == "options")
            continue; // validated complete pair set, order immaterial
        const bool equal = k == "step_s" ? m.at(k).real() == v.real() : io::compact(m.at(k)) == io::compact(v);
        require(equal, "manifest/frozen backend mismatch: " + k);
    }
    const auto& canonical = prepared.identity().canonical;
    const auto& embedded = m.at("dynamic_config_canonical").str();
    require(embedded == canonical && sha256(embedded) == m.at("dynamic_config_canonical_sha256").str() &&
                embedded.size() == m.at("dynamic_config_canonical_bytes").uint64(),
            "canonical hash/bytes mismatch");
    require(io::compact(io::encodeConfig(io::decodeConfig(io::parse(embedded)))) + "\n" == embedded, "noncanonical snapshot");
    fs::path directory;
    for (unsigned i = 0; i < 100; ++i) {
        auto candidate = fs::temp_directory_path() / ("vehicle-dynamic-replay-" +
                                                      std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + "-" + std::to_string(i));
        if (fs::create_directory(candidate)) {
            directory = candidate;
            break;
        }
    }
    require(!directory.empty(), "cannot own replay scratch directory");
    const auto temporary = directory / "recomputed.csv";
    struct Cleanup {
        fs::path dir;
        std::vector<fs::path> files;
        ~Cleanup() {
            std::error_code ec;
            for (const auto& p : files)
                fs::remove(p, ec);
            fs::remove(dir, ec); // no remove_all: foreign content is never deleted
        }
    } cleanup{directory, {}};
    cleanup.files.reserve(3);
    DynamicRecorder::run(prepared, temporary, {}, false, &cleanup.files); // same writer, no completed manifest
    const auto original = table(csv), recomputed = table(temporary);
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
