#include "aeromap_test_helpers.hpp"
#include <algorithm>
#include <iostream>
#include <map>
#include <sstream>
#include <vector>

namespace {
using namespace vehicle;
using namespace vehicle::app;
using namespace aerotest;

fs::path record(const fs::path& dir, const Options& opts) {
    const auto csv = dir / "run.csv";
    const auto request = parseOptions(opts);
    runToCsv(request, csv);
    auto m = describe(request, "cli");
    m.replayable = true;
    attachCsv(m, csv);
    writeManifest(m, manifestPathFor(csv));
    return manifestPathFor(csv);
}
struct Table {
    std::vector<std::string> columns;
    std::vector<std::map<std::string, double>> rows;
};
Table table(const fs::path& path) {
    std::istringstream in(read(path));
    Table out;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r')
            line.pop_back();
        if (line.starts_with('#'))
            continue;
        std::stringstream fields(line);
        std::vector<std::string> cells;
        for (std::string cell; std::getline(fields, cell, ',');)
            cells.push_back(cell);
        if (out.columns.empty()) {
            out.columns = cells;
            continue;
        }
        require(cells.size() == out.columns.size(), "all new/old columns present");
        std::map<std::string, double> row;
        for (std::size_t i = 0; i < cells.size(); ++i)
            row[out.columns[i]] = cells[i].empty() ? std::numeric_limits<double>::quiet_NaN() : std::stod(cells[i]);
        out.rows.push_back(std::move(row));
    }
    return out;
}

void a6() {
    for (bool mapped : {false, true}) {
        const auto dir = scratch(mapped ? "a6-map" : "a6-old");
        auto opts = mapped ? options(VEHICLE_PLANAR_MAP) : Options{{"--model", "extended"}, {"--duration", "0.01"}};
        const auto path = record(dir, opts);
        auto m = readManifest(path);
        const auto csv = dir / "run.csv";
        auto lf = read(csv);
        lf.erase(std::remove(lf.begin(), lf.end(), '\r'), lf.end());
        for (bool crlf : {false, true})
            for (bool terminated : {false, true}) {
                std::string bytes;
                for (char ch : lf)
                    bytes += (ch == '\n' && crlf) ? "\r\n" : std::string(1, ch);
                if (!terminated)
                    bytes.resize(bytes.size() - (crlf ? 2 : 1));
                write(csv, bytes);
                attachCsv(m, csv);
                writeManifest(m, path);
                const auto result = replay(path);
                require(result.hashMatches && result.structureMatches && result.rows == 11 && result.passed &&
                            result.maxNormalizedDifference == 0,
                        "A6 all columns LF/CRLF/final unterminated reproduced");
                require(!fs::exists(dir / "run.csv.replay.tmp"), "RAII replay cleanup");
            }
        if (mapped) {
            // Re-sign altered interval input: numeric comparison must catch a NEW column.
            auto bytes = lf;
            const auto header = bytes.find("\ntime_s,");
            const auto row = bytes.find('\n', header + 1) + 1;
            const auto end = bytes.find('\n', row);
            const auto comma = bytes.rfind(',', end);
            bytes.replace(comma + 1, end - comma - 1, "123");
            write(csv, bytes);
            attachCsv(m, csv);
            writeManifest(m, path);
            const auto result = replay(path);
            require(!result.passed && result.worstColumn == "aero_interval_applied_mz_cg_Nm",
                    "new interval columns are actually compared");
        }
    }
    const auto dir = scratch("a6-legacy");
    require(replay(record(dir, {{"--duration", "0.01"}})).passed, "legacy old manifest still replayable");
}
void a7() {
    const auto dir = scratch("a7");
    const auto map = dir / "map.aeromap";
    const auto raw = read(VEHICLE_PLANAR_MAP);
    write(map, raw);
    const auto path = record(dir, options(map));
    const auto good = read(path);
    const auto goodManifest = readManifest(path);
    const auto fail = [&] {
        bool failed = false;
        try {
            failed = !replay(path).passed;
        } catch (const std::exception&) {
            failed = true;
        }
        require(failed, "A7 tamper must fail, never REPRODUCED");
        require(!fs::exists(dir / "run.csv.replay.tmp"), "tamper cleanup");
    };
    fs::remove(map);
    fail();
    write(map, raw);
    // Same-byte-count valid map changes SHA and FNV; neither size nor FNV alone suffice.
    auto changed = raw;
    const auto where = changed.find("-0.3,0.12");
    require(where != std::string::npos, "fixture coefficient exists");
    changed[where + 3] = '4';
    require(changed.size() == raw.size(), "same length tamper");
    write(map, changed);
    fail();
    write(map, raw);
    for (const std::string key : {"aeromap_path", "aeromap_sha256", "aeromap_fnv1a64", "aeromap_schema",
                                  "aero_policy", "ride_height_m", "aeromap_provenance"}) {
        auto bytes = good;
        const auto first = bytes.find("  \"" + key + "\"");
        const auto last = bytes.find('\n', first);
        require(first != std::string::npos && last != std::string::npos, "required map key exists");
        bytes.erase(first, last - first + 1);
        write(path, bytes);
        fail();
        write(path, good);
    }
    for (int field = 0; field < 10; ++field) {
        auto m = goodManifest;
        switch (field) {
        case 0:
            m.aeromap->sha256[0] = m.aeromap->sha256[0] == '0' ? '1' : '0';
            break;
        case 1:
            m.aeromap->fnv1a64[0] = m.aeromap->fnv1a64[0] == '0' ? '1' : '0';
            break;
        case 2:
            m.aeromap->schema = "aeromap-2";
            break;
        case 3:
            m.aeromap->provenance = "measured";
            break; // no fixture reclassification
        case 4:
            m.aeromap->policy = "scientific";
            break;
        case 5:
            m.aeromap->rideHeightM = 0.16;
            break;
        case 6:
            m.aeromap->path += ".missing";
            break;
        case 7:
            m.model = "legacy";
            break;
        case 8:
            m.manifestSchema = "vehicle-experiment-manifest-1";
            break;
        case 9:
            m.integrator = "invented";
            break;
        }
        writeManifest(m, path);
        fail();
        write(path, good);
    }
    // schema2 cannot silently default all absent map metadata.
    auto bytes = good;
    for (const std::string key : {"aeromap_path", "aeromap_sha256", "aeromap_fnv1a64", "aeromap_schema",
                                  "aero_policy", "ride_height_m", "aeromap_provenance"}) {
        const auto first = bytes.find("  \"" + key + "\"");
        bytes.erase(first, bytes.find('\n', first) - first + 1);
    }
    write(path, bytes);
    fail();
    write(path, good);
    bytes = good;
    bytes.insert(bytes.find("  \"model\""), "  \"model\": \"extended\",\n");
    write(path, bytes);
    fail();
    write(path, good);
    // CSV verification precedes map file access (returns hash mismatch, not missing-map exception).
    write(dir / "run.csv", read(dir / "run.csv") + "0\n");
    fs::remove(map);
    const auto result = replay(path);
    require(!result.hashMatches && !result.passed, "CSV first even when map is missing");
}
void a11() {
    const auto dir = scratch("a11");
    const auto path = record(dir, options(VEHICLE_PLANAR_MAP));
    const auto m = readManifest(path);
    const auto& a = *m.aeromap;
    require(m.manifestSchema == "vehicle-experiment-manifest-2" && m.csvSchema == mappedCsvSchema &&
                m.modelVersion == mappedModelVersion && m.integrator == mappedIntegrator,
            "exact mapped versions");
    require(a.sha256 == sha256File(VEHICLE_PLANAR_MAP) && a.sha256.size() == 64 && a.fnv1a64.size() == 16 &&
                a.schema == "aeromap-1" && a.provenance == "assumed" && a.policy == "exploratory" &&
                *a.rideHeightM == 0.15 && fs::path(std::u8string(a.path.begin(), a.path.end())).is_absolute(),
            "frozen metadata");
    std::ostringstream fnv;
    fnv << std::hex << std::setw(16) << std::setfill('0') << aero::fnv1a64(read(VEHICLE_PLANAR_MAP));
    require(a.fnv1a64 == fnv.str(), "FNV exact 16 hex raw-byte identifier");
    const auto bytes = read(dir / "run.csv");
    require(bytes.find("unsupported_components=load_rejected") != std::string::npos &&
                bytes.find("Fx_vx_only") != std::string::npos && bytes.find("WARNING: explicit exploratory") != std::string::npos &&
                bytes.find("attitude=[1,0,0,0]") == std::string::npos,
            "truthful mapped header");
    const auto t = table(dir / "run.csv");
    const std::vector<std::string> added{
        "relative_air_x_m_s", "relative_air_y_m_s", "aero_beta_rad", "aero_beta_defined",
        "aero_y_N", "aero_mz_cg_Nm", "aero_z_N", "aero_mx_cg_Nm", "aero_my_cg_Nm", "aero_ride_height_m",
        "aero_lookup_warnings", "aero_step_warnings", "aero_interval_defined", "aero_lateral_unapplied",
        "aero_lateral_unapplied_reason", "aero_longitudinal_hold_vy_m_s", "aero_longitudinal_hold_heading_rad",
        "aero_hold_endpoint_relative_air_m_s", "aero_hold_endpoint_beta_rad", "aero_hold_endpoint_beta_defined",
        "aero_hold_endpoint_fx_N", "aero_hold_endpoint_fy_N", "aero_hold_endpoint_mz_cg_Nm",
        "aero_hold_endpoint_warnings", "aero_interval_applied_y_N", "aero_interval_applied_mz_cg_Nm"};
    require(t.columns.size() >= added.size(), "new columns count");
    require(std::equal(added.begin(), added.end(), t.columns.end() - added.size()), "exact DES appended column order");
    const auto request = parseOptions(options(VEHICLE_PLANAR_MAP));
    auto params = request.extended.lateralAssumed;
    params.massKg = request.config.massKg;
    lateral::State prior{};
    for (std::size_t i = 0; i < t.rows.size(); ++i) {
        const auto& r = t.rows[i];
        for (const auto& key : added)
            require(std::isfinite(r.at(key)), "finite numeric mapped record");
        require(r.at("aero_z_N") == 0 && r.at("aero_mx_cg_Nm") == 0 && r.at("aero_my_cg_Nm") == 0, "unsupported exact zero");
        const auto vx = r.at("speed_x_m_s"), vy = r.at("lateral_velocity_m_s"), psi = r.at("heading_rad");
        const double ux = vx - 3 * std::cos(psi), uy = vy + 3 * std::sin(psi) - 2;
        near(r.at("relative_air_x_m_s"), ux);
        near(r.at("relative_air_y_m_s"), uy);
        near(r.at("relative_air_m_s"), std::sqrt(ux * ux + uy * uy));
        near(r.at("aero_beta_rad"), std::atan2(uy, ux));
        const auto qa = 0.5 * r.at("density_kg_m3") * (ux * ux + uy * uy) * 2;
        near(r.at("aero_x_N"), qa * (-0.3));
        near(r.at("aero_y_N"), qa * 0.12);
        near(r.at("aero_mz_cg_Nm"), qa * (3 * 0.015 + 0.7 * 0.12 + 0.2 * 0.3));
        if (i == 0) {
            require(r.at("aero_interval_defined") == 0 && r.at("aero_lateral_unapplied_reason") == 2, "t=0 no interval");
            continue;
        }
        const auto& old = t.rows[i - 1];
        near(r.at("aero_longitudinal_hold_vy_m_s"), old.at("lateral_velocity_m_s"), 0);
        near(r.at("aero_longitudinal_hold_heading_rad"), old.at("heading_rad"), 0);
        const auto hu = vx - 3 * std::cos(old.at("heading_rad"));
        const auto hv = old.at("lateral_velocity_m_s") + 3 * std::sin(old.at("heading_rad")) - 2;
        near(r.at("aero_hold_endpoint_relative_air_m_s"), std::sqrt(hu * hu + hv * hv));
        const auto hqa = 0.5 * r.at("density_kg_m3") * (hu * hu + hv * hv) * 2;
        near(r.at("aero_interval_applied_y_N"), hqa * 0.12);
        near(r.at("aero_interval_applied_mz_cg_Nm"), hqa * (3 * 0.015 + 0.7 * 0.12 + 0.2 * 0.3));
        const auto next = lateral::advance(params, prior, vx, request.extended.steerAngleRad, 0.001,
                                           {r.at("aero_interval_applied_y_N"), r.at("aero_interval_applied_mz_cg_Nm")});
        near(r.at("lateral_velocity_m_s"), next.lateralVelocityMps);
        near(r.at("yaw_rate_rad_s"), next.yawRateRadS);
        prior = next;
    }
    require(t.rows.back().at("aero_y_N") != t.rows.back().at("aero_interval_applied_y_N"),
            "published wind/force DIFFER from actual interval input, both recorded");
    // Endpoint force trapezoids are not the DP5 stage work quadrature.
    double trapezoid = 0;
    for (std::size_t i = 1; i < t.rows.size(); ++i) {
        const auto& x = t.rows[i - 1];
        const auto& y = t.rows[i];
        trapezoid += 0.5 * (y.at("time_s") - x.at("time_s")) *
                     (x.at("aero_x_N") * x.at("speed_x_m_s") + y.at("aero_x_N") * y.at("speed_x_m_s"));
    }
    require(std::abs(trapezoid - t.rows.back().at("aero_work_J")) > 1e-9, "work is stage quadrature, not published trapezoid");

    // Exactly below/equal/above 0.5: zero longitudinal force makes endpoint exact.
    for (double speed : {0.49, 0.5, 0.51}) {
        auto req = parseOptions(options(VEHICLE_PLANAR_MAP));
        auto& c = req.extended;
        c.base.powertrain = Powertrain::Electric;
        c.frontDriveTorqueFraction = 0;
        c.base.initialSpeedMps = speed;
        c.base.throttle = 0;
        c.base.rollingCoefficient = 0;
        c.accessoryPowerW = 0;
        c.base.windMps = 0;
        c.crossWindMps = 1;
        c.steerAngleRad = 0;
        c.base.durationS = 0.001;
        for (auto& n : c.mappedAero->map.coefficients) {
            n.cx = 0;
            n.cy = 0.01;
            n.cmz = 0;
        }
        c.mappedAero->map.momentReferencePointBodyM = {0, 0, 0};
        runToCsv(req, dir / "low.csv");
        const auto row = table(dir / "low.csv").rows.back();
        require(row.at("speed_x_m_s") == speed, "boundary speed exact");
        require(row.at("aero_y_N") != 0, "map Fy remains explicitly observable");
        if (speed < 0.5) {
            require(row.at("aero_lateral_unapplied") == 1 && row.at("aero_lateral_unapplied_reason") == 1 &&
                        row.at("aero_interval_applied_y_N") == 0 && row.at("lateral_velocity_m_s") == 0,
                    "low speed unapplied, no proxy fallback");
        } else
            require(row.at("aero_lateral_unapplied") == 0 && row.at("aero_interval_applied_y_N") != 0, ">=0.5 applies mapped Fy");
    }
    // Decelerating through floor: next hold uses PUBLISHED zero, not hidden vy.
    auto c = config();
    c.base.initialSpeedMps = 0.55;
    c.base.durationS = 0.2;
    c.base.powertrain = Powertrain::Electric;
    c.frontDriveTorqueFraction = 0;
    c.base.throttle = 0;
    c.base.brake = 0.5;
    c.crossWindMps = 1;
    for (auto& n : c.mappedAero->map.coefficients) {
        n.cy = 0.001;
        n.cmz = 0;
    }
    ExtendedExperiment crossing(c);
    bool crossed = false;
    while (crossing.snapshot().motion.status != RunStatus::Completed) {
        crossing.step();
        const auto s = crossing.snapshot();
        if (s.motion.speedMps < 0.5) {
            require(s.mappedAeroStep.lateralUnapplied && s.mappedAeroStep.appliedY == 0 &&
                        s.lateralVelocityMps == 0 && s.yawRateRadS == 0 && s.lateralAccelerationMps2 == 0,
                    "crossing floor record");
            if (s.motion.status != RunStatus::Completed) {
                crossing.step();
                require(crossing.snapshot().mappedAeroStep.longitudinalHold.lateralVelocityMps == 0, "public-zero hold rule");
            }
            crossed = true;
            break;
        }
    }
    require(crossed, "deceleration fixture crosses minimum speed");
    // Exploratory height/domain warnings persist even if Fx=0 and no lateral step.
    auto opts = options(VEHICLE_PLANAR_MAP);
    for (auto& [key, value] : opts)
        if (key == "--ride-height-m")
            value = "0.3";
    const auto warningPath = record(dir, opts);
    (void)warningPath;
    require(static_cast<unsigned>(table(dir / "run.csv").rows.back().at("aero_step_warnings")) & aero::RideHeightClamped,
            "accepted-step warnings recorded");
    const auto oldPath = record(dir, {{"--model", "extended"}, {"--duration", "0.001"}});
    const auto old = readManifest(oldPath);
    require(!old.aeromap && old.csvSchema == "longitudinal-slip-thermal-8" &&
                read(dir / "run.csv").find("aero_beta_defined") == std::string::npos &&
                read(oldPath).find("aeromap_sha256") == std::string::npos,
            "old CSV and manifest no empty new keys");
    // Freeze happens before execution: describe never rehashes a changed file.
    const auto localMap = dir / "frozen.aeromap";
    write(localMap, read(VEHICLE_PLANAR_MAP));
    const auto frozen = parseOptions(options(localMap));
    write(localMap, read(localMap) + "# replaced after prepare\n");
    runToCsv(frozen, dir / "frozen.csv");
    const auto frozenManifest = describe(frozen, "cli");
    require(frozenManifest.aeromap->sha256 != sha256File(localMap), "do not overwrite frozen old hash after run");
}
void a12() {
    const auto dir = scratch("a12");
    const auto path = record(dir, options(VEHICLE_PLANAR_MAP));
    const auto m = readManifest(path);
    require(m.scientificValidation == "unvalidated" && m.executionStatus == "completed" &&
                m.aeromap->provenance == "assumed" && replay(path).passed,
            "replay completion does not validate vehicle");
    auto opts = options(VEHICLE_PLANAR_MAP);
    for (auto& [key, value] : opts)
        if (key == "--aero-policy")
            value = "scientific";
    require(rejects<std::invalid_argument>([&] { parseOptions(opts); }).find("assumed") != std::string::npos, "scientific assumed rejected");
    const auto map = dir / "estimated.aeromap";
    auto bytes = read(VEHICLE_PLANAR_MAP);
    bytes.replace(bytes.find("provenance=assumed"), std::string("provenance=assumed").size(), "provenance=estimated");
    write(map, bytes);
    for (auto& [key, value] : opts)
        if (key == "--aeromap")
            value = utf8(map);
    require(rejects<std::invalid_argument>([&] { parseOptions(opts); }).find("estimated") != std::string::npos, "scientific estimated rejected");
    // Structural/domain allowed in-memory provenance label is NOT authentication.
    // No synthetic file is relabeled measured/official/calibrated to bypass this gate.
    auto c = config();
    c.mappedAero->policy = aero::LookupPolicy::Scientific;
    ExtendedExperiment domain(c);
    domain.step();
    require(domain.snapshot().motion.status != RunStatus::Failed, "domain permission is distinct from app source authorization");
}
void a13() {
    const auto frozen = freezeStageAeromap(VEHICLE_STAGE_MAP);
    require(frozen.format == "aeromap-component-cell-2" && frozen.schema == "aeromap-component-cell-2" &&
                frozen.policy == "exploratory" && !frozen.stageMapEligible,
            "stage freeze header");
    require(frozen.sourceSha256.size() == 64 && frozen.sha256 == frozen.sourceSha256 &&
                frozen.evidenceSha256.size() == 64,
            "stage source/evidence hashes");
    require(frozen.stageAxes.size() == 6 && frozen.stageAxes[0].name == "U" && !frozen.stageAxes[0].active &&
                frozen.stageAxes[1].name == "beta" && frozen.stageAxes[1].active &&
                frozen.stageAxes[1].values.size() == 2,
            "six explicit axes");
    require(frozen.hasQPoint && frozen.qPointBodyM[0] == 0.5 && frozen.qPointBodyM[1] == -0.2 &&
                frozen.rideHeightM && *frozen.rideHeightM == 0.15,
            "Q point and fixed ride height");
    const auto dir = scratch("a13");
    const auto path = record(dir, options(VEHICLE_PLANAR_MAP));
    auto m = readManifest(path);
    m.aeromap = frozen;
    writeManifest(m, path);
    const auto back = readManifest(path);
    const auto& a = *back.aeromap;
    require(a.format == frozen.format && a.sha256 == frozen.sha256 && a.sourceSha256 == frozen.sourceSha256 &&
                a.evidenceSha256 == frozen.evidenceSha256 && a.stageAxes.size() == 6 &&
                a.stageAxes[1].active && a.stageAxes[1].values.size() == 2 && a.hasQPoint &&
                a.qPointBodyM[2] == 0.8 && !a.stageMapEligible,
            "stage freeze write/read roundtrip");
}

void a14() {
    const auto dir = scratch("a14");
    const auto path = record(dir, options(VEHICLE_PLANAR_MAP));
    auto m = readManifest(path);
    m.aeromap = freezeStageAeromap(VEHICLE_STAGE_MAP);
    writeManifest(m, path);
    auto bytes = read(path);
    const std::string stage = "\"aeromap_format\": \"aeromap-component-cell-2\"";
    const auto at = bytes.find(stage);
    require(at != std::string::npos, "stage format present");
    bytes.replace(at, stage.size(), "\"aeromap_format\": \"aeromap-1\"");
    write(path, bytes);
    require(rejects<std::runtime_error>([&] { readManifest(path); }).find("Legacy AeroMap") != std::string::npos,
            "legacy manifest cannot carry stage axes");
}
void a15() {
    require(rejects<std::invalid_argument>([&] {
                parseOptions({{"--stage-aeromap", VEHICLE_STAGE_MAP}});
            }).find("typed unsupported") != std::string::npos,
            "stage AeroMap CLI is explicitly typed unsupported");
    const auto legacyStage = rejects<std::invalid_argument>([&] {
        parseOptions({{"--aeromap", VEHICLE_STAGE_MAP}, {"--aero-policy", "exploratory"},
                      {"--ride-height-m", "0.15"}, {"--model", "extended"}});
    });
    require(legacyStage.find("aeromap import") != std::string::npos,
            "legacy aeromap reader rejects the stage schema instead of guessing");
}

void a16() {
    const auto dir = scratch("a16");
    const auto path = record(dir, options(VEHICLE_PLANAR_MAP));
    auto m = readManifest(path);
    m.aeromap = freezeStageAeromap(VEHICLE_STAGE_MAP);
    writeManifest(m, path);
    require(rejects<std::runtime_error>([&] { replay(path); }).find("Stage AeroMap") != std::string::npos,
            "stage manifest replay is typed unsupported");
}
void a17() {
    const auto frozen = freezeStageAeromap(VEHICLE_STAGE_APPROVED_MAP);
    require(frozen.stageMapEligible && frozen.policy == "scientific" && !frozen.format.empty(),
            "approved eligible map freezes with scientific policy");
    require(frozen.sourceSha256.size() == 64 && frozen.evidenceSha256.size() == 64 && frozen.stageAxes.size() == 6,
            "approved stage record hashes/axes");
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 2, "case required");
        const std::string name = argv[1];
        if (name == "a6_replay")
            a6();
        else if (name == "a7_tamper")
            a7();
        else if (name == "a11_records")
            a11();
        else if (name == "a12_unvalidated")
            a12();
        else if (name == "a13_stage_freeze")
            a13();
        else if (name == "a14_stage_format_conflict")
            a14();
        else if (name == "a15_stage_cli_unsupported")
            a15();
        else if (name == "a16_stage_replay_unsupported")
            a16();
        else if (name == "a17_stage_approved_policy")
            a17();
        else
            throw std::invalid_argument("unknown case " + name);
        std::cout << name << " passed (UNVALIDATED vehicle)\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
