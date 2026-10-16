#include "vehicle/experiment_report.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/road.hpp"
#include "strict_json.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <charconv>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <locale>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace vehicle::app {
namespace {
namespace fs = std::filesystem;
using dynamic_io::Json;
constexpr std::size_t manifestLimit = 1 << 20, csvLimit = 64 << 20;
constexpr std::size_t lineLimit = 64 << 10, rowLimit = 200000;
constexpr std::string_view extendedIntegrator =
    "Dormand_Prince_5_4_error_control_stiffness_microsteps_zero_events";

[[noreturn]] void fail(std::string_view message) {
    throw std::runtime_error("Experiment report: " + std::string(message));
}
std::string utf8(const fs::path& path) {
    const auto value = path.u8string();
    return {value.begin(), value.end()};
}
fs::path fromUtf8(const std::string& value) {
    return fs::path(std::u8string(value.begin(), value.end()));
}
// One display boundary for all untrusted text. Known path values show only
// their relative name, including Windows paths when inspecting on Linux.
std::string display(std::string_view value, bool path = false) {
    if (path) {
        const auto last = value.find_last_of("/\\");
        if (last != std::string_view::npos)
            value.remove_prefix(last + 1);
        else if (value.size() > 1 && value[1] == ':')
            value.remove_prefix(2);
    }
    if (value.empty())
        return "缺失";
    std::string result;
    for (const auto c : value) {
        switch (c) {
        case '&':
            result += "&amp;";
            break;
        case '<':
            result += "&lt;";
            break;
        case '>':
            result += "&gt;";
            break;
        case '"':
            result += "&quot;";
            break;
        case '\'':
            result += "&#39;";
            break;
        default:
            if (static_cast<unsigned char>(c) < 0x20 && c != '\n' && c != '\t')
                result += "&#xfffd;";
            else
                result += c;
        }
    }
    return result;
}
std::string numeric(double value) {
    std::ostringstream stream;
    stream.imbue(std::locale::classic());
    stream << std::setprecision(17) << value;
    return stream.str();
}
double finiteNumber(std::string_view cell) {
    double number = 0;
    const auto parsed = std::from_chars(cell.data(), cell.data() + cell.size(), number);
    if (cell.empty() || parsed.ec != std::errc{} || parsed.ptr != cell.data() + cell.size() || !std::isfinite(number))
        fail("CSV contains a missing or invalid finite numeric cell");
    return number;
}
std::string boundedRead(const fs::path& path, std::size_t maximum, bool csv) {
    if (!fs::is_regular_file(path) || fs::file_size(path) > maximum)
        fail(csv ? "CSV is not a regular file or exceeds 64 MiB" : "manifest is not a regular file or exceeds 1 MiB");
    std::ifstream input(path, std::ios::binary);
    if (!input)
        fail("cannot open input record");
    std::string result;
    std::array<char, 8192> buffer{};
    std::size_t lineBytes = 0;
    while (input) {
        input.read(buffer.data(), static_cast<std::streamsize>(buffer.size()));
        const auto count = static_cast<std::size_t>(input.gcount());
        if (count > maximum - result.size())
            fail(csv ? "CSV exceeds 64 MiB while reading" : "manifest exceeds 1 MiB while reading");
        if (csv)
            for (std::size_t i = 0; i < count; ++i) {
                if (buffer[i] == '\n')
                    lineBytes = 0;
                else if (++lineBytes > lineLimit)
                    fail("CSV line exceeds 64 KiB");
            }
        result.append(buffer.data(), count);
    }
    if (!input.eof() || input.bad())
        fail("input read failed");
    return result;
}
std::vector<std::string_view> split(std::string_view line) {
    std::vector<std::string_view> cells;
    for (;;) {
        const auto at = line.find(',');
        cells.push_back(line.substr(0, at));
        if (at == std::string_view::npos)
            return cells;
        line.remove_prefix(at + 1);
    }
}
bool hex(const std::string& text, std::size_t size) {
    return text.size() == size && text.find_first_not_of("0123456789abcdef") == std::string::npos;
}
struct Contract {
    std::string schema, model, version, integrator;
    bool extended = false, grade = false, mapped = false;
};
Contract contract(const Json& root) {
    const auto schema = root.at("csv_schema").str();
    Contract c;
    if (schema == "longitudinal-demo-1")
        c = {schema, "legacy", "assumed-1d-v0.1", "implicit-midpoint"};
    else if (schema == gradeCsvSchema)
        c = {schema, "legacy", gradeModelVersion, "implicit-midpoint", false, true};
    else if (schema == "longitudinal-slip-thermal-4")
        c = {schema, "extended", "assumed-fixed-split-slip-thermal-v0.4", std::string(extendedIntegrator), true};
    else if (schema == extendedGradeCsvSchema)
        c = {schema, "extended", extendedGradeModelVersion, std::string(extendedIntegrator), true, true};
    else if (schema == mappedCsvSchema)
        c = {schema, "extended", mappedModelVersion, mappedIntegrator, true, false, true};
    else
        fail("unsupported CSV schema (dynamic manifest3 is not supported)");
    if (root.at("model").str() != c.model || root.at("model_version").str() != c.version ||
        root.at("integrator").str() != c.integrator ||
        root.at("manifest_schema").str() != (c.mapped ? "vehicle-experiment-manifest-2" : "vehicle-experiment-manifest-1"))
        fail("manifest schema, model, version or integrator combination is inconsistent");
    return c;
}
// Literal field/unit contracts from CsvWriter and ExtendedCsvWriter. Comparing
// the whole ordered header also rejects duplicate, missing and extra columns.
std::string columnContract(const Contract& c) {
    std::string result;
    if (!c.extended) {
        result = c.grade ? "time_s,road_distance_m,speed_t_m_s,acceleration_t_m_s2,drive_t_N,brake_t_N,aero_t_N,rolling_t_N,normal_n_N,gravity_world_z_N,"
                         : "time_s,position_x_m,speed_x_m_s,acceleration_x_m_s2,drive_x_N,brake_x_N,aero_x_N,rolling_x_N,normal_z_N,gravity_z_N,";
        result += "shaft_rad_s,shaft_Nm,wheel_angle_rad,mechanical_W,kinetic_J,work_J,dissipated_J,energy_residual_J";
        if (c.grade)
            result += ",grade,road_angle_rad,world_x_m,world_z_m,gravity_t_N,potential_J,domain_reaction_N";
        return result;
    }
    result = c.grade ? "time_s,road_distance_m,speed_t_m_s,acceleration_t_m_s2,contact_t_N,aero_t_N,relative_air_t_m_s,density_kg_m3,normal_n_N,gravity_world_z_N,"
                     : "time_s,position_x_m,speed_x_m_s,acceleration_x_m_s2,contact_x_N,aero_x_N,relative_air_m_s,density_kg_m3,normal_z_N,gravity_z_N,";
    result += "gear,shift_phase,boost_fraction,engine_K,engine_heat_W,engine_cooling_W,engine_torque_factor,shaft_rad_s,shaft_Nm,wheel_source_W,drive_torque_Nm,engine_brake_Nm,front_drive_torque_fraction";
    for (const auto* axle : {"front", "rear"})
        for (const std::string_view field : {"wheel_rad_s", "wheel_angle_rad", "force_x_N", "normal_z_N", "slip_ratio", "slip_velocity_m_s", "slip_W", "tire_K", "mu", "drive_Nm", "engine_brake_Nm", "brake_Nm", "rolling_Nm", "heat_W", "cooling_W"}) {
            result += ',';
            result += axle;
            result += '_';
            result += c.grade && field == "force_x_N" ? "force_t_N" : c.grade && field == "normal_z_N" ? "normal_n_N"
                                                                                                       : field;
        }
    result += ",body_kinetic_J,wheel_kinetic_J,source_work_J,aero_work_J,slip_J,brake_J,rolling_J,engine_brake_J,mechanical_residual_J,tire_heat_J,tire_cooling_J,engine_heat_J,engine_cooling_J,thermal_residual_J,domain_reaction_N,internal_substeps,yaw_rate_rad_s,lateral_velocity_m_s,lateral_accel_m_s2,path_radius_m,heading_rad,lateral_pos_m,steer_rad,world_x_m,";
    result += c.grade ? "front_left_normal_n_N,front_right_normal_n_N,rear_left_normal_n_N,rear_right_normal_n_N" : "front_left_normal_z_N,front_right_normal_z_N,rear_left_normal_z_N,rear_right_normal_z_N";
    if (c.grade)
        result += ",grade,road_angle_rad,world_z_m,gravity_t_N,potential_J";
    if (c.mapped)
        result += ",relative_air_x_m_s,relative_air_y_m_s,aero_beta_rad,aero_beta_defined,aero_y_N,aero_mz_cg_Nm,aero_z_N,aero_mx_cg_Nm,aero_my_cg_Nm,aero_ride_height_m,aero_lookup_warnings,aero_step_warnings,aero_interval_defined,aero_lateral_unapplied,aero_lateral_unapplied_reason,aero_longitudinal_hold_vy_m_s,aero_longitudinal_hold_heading_rad,aero_hold_endpoint_relative_air_m_s,aero_hold_endpoint_beta_rad,aero_hold_endpoint_beta_defined,aero_hold_endpoint_fx_N,aero_hold_endpoint_fy_N,aero_hold_endpoint_mz_cg_Nm,aero_hold_endpoint_warnings,aero_interval_applied_y_N,aero_interval_applied_mz_cg_Nm";
    return result;
}
struct Sample {
    double time, speed, acceleration;
};
struct Record {
    Json metadata;
    Contract identity;
    fs::path manifest, csv;
    std::string manifestDigest, csvDigest;
    std::size_t csvBytes = 0;
    std::vector<Sample> samples;
    std::vector<std::string> comments;
    std::map<std::string, std::string> options;
};
std::optional<std::string> optionalText(const Json& root, std::string_view key) {
    const auto at = root.object.find(key);
    if (at == root.object.end())
        return {};
    if (at->second.kind == Json::Kind::String)
        return at->second.str();
    return dynamic_io::compact(at->second);
}
void metadataTypes(const Json& root) {
    dynamic_io::keys(root,
                     {"manifest_schema", "model", "csv_schema", "model_version", "options", "step_s", "integrator", "csv_file", "csv_bytes", "csv_sha256"},
                     {"entry_point", "events", "seed", "solver_threads", "parameter_provenance", "execution_status", "scientific_validation", "replayable", "replay_note", "aeromap_path", "aeromap_sha256", "aeromap_fnv1a64", "aeromap_schema", "aero_policy", "ride_height_m", "aeromap_provenance"});
    if (root.at("step_s").real() <= 0)
        fail("manifest step_s must be positive");
    for (const auto* key : {"entry_point", "seed", "parameter_provenance", "execution_status", "scientific_validation", "replay_note", "aeromap_path", "aeromap_sha256", "aeromap_fnv1a64", "aeromap_schema", "aero_policy", "aeromap_provenance"})
        if (root.object.contains(key))
            (void)root.at(key).str();
    if (root.object.contains("solver_threads") && root.at("solver_threads").uint64() != 1)
        fail("unsupported manifest solver_threads");
    if (root.object.contains("seed") && root.at("seed").str() != "none")
        fail("unsupported manifest seed");
    if (root.object.contains("replayable"))
        (void)root.at("replayable").bit();
    if (root.object.contains("parameter_provenance") && !aero::isKnownProvenance(root.at("parameter_provenance").str()))
        fail("unknown parameter provenance");
}
Record load(const fs::path& path) {
    Record record;
    record.manifest = fs::canonical(path);
    const auto manifestBytes = boundedRead(record.manifest, manifestLimit, false);
    record.manifestDigest = sha256(manifestBytes);
    record.metadata = dynamic_io::parse(manifestBytes);
    const auto& root = record.metadata;
    if (root.at("manifest_schema").str() != "vehicle-experiment-manifest-1" &&
        root.at("manifest_schema").str() != "vehicle-experiment-manifest-2")
        fail("unsupported manifest schema; dynamic manifest3 reports are not supported");
    metadataTypes(root);
    record.identity = contract(root);
    const auto& c = record.identity;
    const auto filename = root.at("csv_file").str();
    if (filename.empty() || filename == "." || filename == ".." ||
        filename.find_first_of("/\\:") != std::string::npos || filename.find('\0') != std::string::npos ||
        fromUtf8(filename).has_parent_path() || fromUtf8(filename).is_absolute())
        fail("csv_file must be a bare filename in the manifest directory");
    record.csv = fs::canonical(record.manifest.parent_path() / fromUtf8(filename));
    if (record.csv.parent_path() != record.manifest.parent_path())
        fail("resolved CSV escapes manifest directory");
    const auto csv = boundedRead(record.csv, csvLimit, true);
    record.csvBytes = csv.size();
    record.csvDigest = sha256(csv);
    if (!hex(root.at("csv_sha256").str(), 64) || root.at("csv_bytes").uint64() != csv.size() ||
        record.csvDigest != root.at("csv_sha256").str())
        fail("CSV bytes or SHA-256 do not match the manifest");
    if (root.at("options").kind != Json::Kind::Array)
        fail("manifest options must be an array");
    for (const auto& pair : root.at("options").array) {
        if (pair.kind != Json::Kind::Array || pair.array.size() != 2)
            fail("invalid frozen option pair");
        if (!record.options.emplace(pair.array[0].str(), pair.array[1].str()).second)
            fail("duplicate frozen option");
    }
    const auto modelOption = record.options.find("--model");
    if (modelOption != record.options.end() && modelOption->second != c.model)
        fail("frozen --model contradicts manifest model");
    const auto stepOption = record.options.find("--step-s");
    if (stepOption != record.options.end() && finiteNumber(stepOption->second) != root.at("step_s").real())
        fail("frozen --step-s contradicts manifest step_s");
    if (c.mapped) {
        for (const auto* field : {"aeromap_path", "aeromap_sha256", "aeromap_fnv1a64", "aeromap_schema", "aero_policy", "ride_height_m", "aeromap_provenance"})
            if (!root.object.contains(field))
                fail("mapped record is missing AeroMap metadata");
        if (root.at("aeromap_schema").str() != "aeromap-1")
            fail("unsupported AeroMap schema");
        (void)root.at("ride_height_m").real();
        if (!hex(root.at("aeromap_sha256").str(), 64) || !hex(root.at("aeromap_fnv1a64").str(), 16) ||
            !aero::isKnownProvenance(root.at("aeromap_provenance").str()) ||
            (root.at("aero_policy").str() != "scientific" && root.at("aero_policy").str() != "exploratory"))
            fail("invalid AeroMap metadata");
        for (const auto& [option, key] : {std::pair{"--aeromap", "aeromap_path"}, {"--aero-policy", "aero_policy"}}) {
            const auto at = record.options.find(option);
            if (at == record.options.end() || at->second != root.at(key).str())
                fail("frozen AeroMap options contradict metadata");
        }
        const auto height = record.options.find("--ride-height-m");
        if (height == record.options.end() || finiteNumber(height->second) != root.at("ride_height_m").real())
            fail("frozen AeroMap height contradicts metadata");
    } else {
        for (const auto& [key, value] : root.object) {
            (void)value;
            if (key.starts_with("aeromap_") || key == "aero_policy" || key == "ride_height_m")
                fail("nonmapped schema cannot contain AeroMap metadata");
        }
        for (const auto* key : {"--aeromap", "--aero-policy", "--ride-height-m"})
            if (record.options.contains(key))
                fail("nonmapped schema cannot contain AeroMap options");
    }
    const auto columns = columnContract(c);
    const auto columnCount = split(columns).size();
    bool haveColumns = false, ev = false;
    std::size_t position = 0;
    while (position < csv.size()) {
        const auto end = csv.find('\n', position);
        std::string_view line(csv.data() + position, (end == std::string::npos ? csv.size() : end) - position);
        if (end != std::string::npos && !line.empty() && line.back() == '\r')
            line.remove_suffix(1);
        position = end == std::string::npos ? csv.size() : end + 1;
        if (!haveColumns && line.starts_with('#')) {
            // CSV comments emitted by these five writers are ASCII. Reject
            // invalid/control/non-ASCII comment bytes rather than publishing
            // malformed UTF-8; Unicode filenames/manifest strings stay valid.
            for (const unsigned char byte : line)
                if ((byte < 0x20 && byte != '\t') || byte >= 0x7f)
                    fail("CSV comment is outside the supported ASCII export contract");
            if (line.starts_with("# powertrain=electric;"))
                ev = true;
            record.comments.emplace_back(line);
            continue;
        }
        if (!haveColumns) {
            if (line != columns)
                fail("CSV column names, order or field units do not match schema");
            haveColumns = true;
            continue;
        }
        if (record.samples.size() >= rowLimit)
            fail("CSV exceeds 200000 data records");
        const auto cells = split(line);
        if (cells.size() != columnCount)
            fail("CSV data record has wrong column count");
        Sample sample{};
        for (std::size_t i = 0; i < cells.size(); ++i) {
            if (cells[i].empty() && c.extended && ev && i >= 10 && i <= 16)
                continue; // Export contract: unavailable EV engine/gear fields.
            const double value = finiteNumber(cells[i]);
            if (i == 0)
                sample.time = value;
            if (i == 2)
                sample.speed = value;
            if (i == 3)
                sample.acceleration = value;
        }
        if (!record.samples.empty() && sample.time <= record.samples.back().time)
            fail("CSV time must be strictly increasing");
        record.samples.push_back(sample);
    }
    const auto contains = [&](const std::string& required) {
        return std::any_of(record.comments.begin(), record.comments.end(), [&](const auto& line) { return line.find(required) != std::string::npos; });
    };
    const auto countPrefix = [&](std::string_view prefix) {
        return std::count_if(record.comments.begin(), record.comments.end(), [&](const auto& line) { return line.starts_with(prefix); });
    };
    const auto frame = c.grade ? "# frame=road_tangent_and_normal;" : c.mapped ? "# frame=world_position/body_velocity_force; body_X=forward,Y=left,Z=up;"
                                                                               : "# frame=world; X=forward,Y=left,Z=up;";
    if (record.comments.empty() || record.comments.front() != "# schema=" + c.schema + "; model=" + c.version + "; validation=unvalidated" ||
        !contains(frame) || !contains("# provenance=assumed;") ||
        !contains((c.extended ? "; numerical_method=" : "; integrator=") + c.integrator + (c.extended ? "; thermal_source=" : "; seed=")) ||
        (!contains("# powertrain=electric;") && !contains("# powertrain=combustion;")) ||
        countPrefix("# frame=") != 1 || countPrefix("# schema=") != 1 || countPrefix("# provenance=") != 1 || countPrefix("# powertrain=") != 1 ||
        (c.grade && !contains("# road_geometry=constant-grade-1;")))
        fail("CSV schema, frame, provenance or integrator comments do not match export contract");
    if (c.mapped) {
        const auto declaration = "# aeromap_schema=" + root.at("aeromap_schema").str() +
                                 "; aeromap_provenance=" + root.at("aeromap_provenance").str() +
                                 "; aero_policy=" + root.at("aero_policy").str() +
                                 "; ride_height_m=" + numeric(root.at("ride_height_m").real()) +
                                 "; unsupported_components=load_rejected; validation=unvalidated";
        if (countPrefix("# aeromap_schema=") != 1 ||
            std::find(record.comments.begin(), record.comments.end(), declaration) == record.comments.end())
            fail("CSV AeroMap declarations do not match manifest schema, provenance, policy or ride height");
    }
    // Verify the recorded public step without reconstructing default options.
    const std::string stepKey = c.extended ? "; public_step_s=" : "; step_s=";
    std::size_t matchingSteps = 0;
    for (const auto& comment : record.comments) {
        const auto at = comment.find(stepKey);
        if (at != std::string::npos) {
            const std::string_view rest(comment.data() + at + stepKey.size(), comment.size() - at - stepKey.size());
            if (finiteNumber(rest.substr(0, rest.find(';'))) != root.at("step_s").real())
                fail("CSV public step contradicts manifest step_s");
            ++matchingSteps;
        }
    }
    if (matchingSteps != 1 || !haveColumns || record.samples.empty())
        fail("CSV missing matching step metadata or data records");
    return record;
}

void row(std::ostream& out, std::string_view label, std::string_view value, bool path = false) {
    out << "<tr><th>" << display(label) << "</th><td>" << display(value, path) << "</td></tr>\n";
}
void details(std::ostream& out, const Record& r, char id) {
    out << "<section><h2>" << id << " · 实验记录</h2><table><tbody>";
    row(out, "清单文件", utf8(r.manifest.filename()));
    row(out, "清单 SHA-256（实测）", r.manifestDigest);
    row(out, "CSV 文件", r.metadata.at("csv_file").str());
    row(out, "CSV SHA-256（实测，与声明匹配）", r.csvDigest);
    row(out, "CSV 实测字节数", std::to_string(r.csvBytes));
    for (const auto* key : {"manifest_schema", "csv_schema", "model", "model_version", "entry_point", "integrator", "step_s", "solver_threads", "seed", "parameter_provenance"})
        row(out, key, optionalText(r.metadata, key).value_or(""));
    row(out, "时间范围 time_s / s", numeric(r.samples.front().time) + " → " + numeric(r.samples.back().time));
    row(out, "样本数（包含初始化记录）", std::to_string(r.samples.size()));
    out << "</tbody></table><div class=state><h3>输入声明 · 未重新认证</h3><table><tbody>";
    for (const auto* key : {"execution_status", "scientific_validation", "replayable", "replay_note"})
        row(out, key, optionalText(r.metadata, key).value_or(""));
    out << "</tbody></table><p>replayable / replay_note 仅为记录声明；completed、partial 或 failed 按原记录保留。</p></div>";
    out << "<h3>AeroMap 来源（原始声明；不读取外部图谱）</h3><table><tbody>";
    for (const auto* key : {"aeromap_path", "aeromap_sha256", "aeromap_fnv1a64", "aeromap_schema", "aero_policy", "ride_height_m", "aeromap_provenance"})
        row(out, key, optionalText(r.metadata, key).value_or(""), std::string_view(key) == "aeromap_path");
    out << "</tbody></table><p class=muted>路径类元数据只显示文件名；原始完整值保留在输入清单。</p>";
    out << "<details><summary>原始 CSV 字段定义、单位与坐标声明</summary><pre>";
    for (const auto& comment : r.comments)
        out << display(comment) << '\n';
    out << display(columnContract(r.identity)) << "</pre></details>";
    if (r.identity.extended)
        out << "<p class=muted>电动车记录的 gear、shift_phase、boost_fraction、engine_K、engine_heat_W、engine_cooling_W、engine_torque_factor 空单元格表示缺失/不适用；没有填零。</p>";
    out << "</section>";
}
void comparisonRow(std::ostream& out, std::string_view key, const std::optional<std::string>& a,
                   const std::optional<std::string>& b, bool paired, bool path = false) {
    out << "<tr><th>" << display(key) << "</th><td>" << display(a.value_or(""), path) << "</td>";
    if (paired)
        out << "<td>" << display(b.value_or(""), path) << "</td><td>"
            << (!a ? "仅 B 有" : !b   ? "仅 A 有"
                             : a == b ? "相同"
                                      : "不同")
            << "</td>";
    out << "</tr>";
}
void configuration(std::ostream& out, const Record& a, const std::optional<Record>& b) {
    out << "<section><h2>冻结配置" << (b ? "对照" : "记录") << "</h2><p>按原始记录展示；缺失与零值不同。未重建默认选项，未插值对齐，未计算验证误差或精度排名。</p><table><thead><tr><th>字段 / 选项</th><th>A</th>";
    if (b)
        out << "<th>B</th><th>记录差异</th>";
    out << "</tr></thead><tbody>";
    for (const auto* key : {"model", "model_version", "integrator", "step_s", "parameter_provenance", "aeromap_schema", "aeromap_sha256", "aeromap_provenance"})
        comparisonRow(out, key, optionalText(a.metadata, key), b ? optionalText(b->metadata, key) : std::nullopt, b.has_value());
    std::set<std::string> keys;
    for (const auto& [key, value] : a.options) {
        (void)value;
        keys.insert(key);
    }
    if (b)
        for (const auto& [key, value] : b->options) {
            (void)value;
            keys.insert(key);
        }
    const auto option = [](const Record& record, const std::string& key) -> std::optional<std::string> {
        const auto at = record.options.find(key);
        return at == record.options.end() ? std::nullopt : std::make_optional(at->second);
    };
    for (const auto& key : keys)
        comparisonRow(out, key, option(a, key), b ? option(*b, key) : std::nullopt, b.has_value(), key == "--aeromap");
    out << "</tbody></table></section>";
}
// Scale before subtracting: even finite values of opposite signs near DBL_MAX
// cannot overflow. A constant range uses a fixed normalized pad. No resampling.
struct Axis {
    double scale = 1, low = 0, high = 0;
    void include(double value) { scale = std::max(scale, std::abs(value)); }
    void range(double minimum, double maximum) {
        low = minimum / scale;
        high = maximum / scale;
        if (low == high) {
            low -= 0.5;
            high += 0.5;
        }
    }
    double fraction(double value) const { return std::clamp((value / scale - low) / (high - low), 0.0, 1.0); }
};
std::string meaning(const Contract& c) {
    return c.grade ? "坡面切向 +t（road tangent）" : c.mapped ? "车体 +X（body X；世界位置另存）"
                                                              : "世界 +X（world X）";
}
void chart(std::ostream& out, const Record& a, const std::optional<Record>& b, bool acceleration) {
    const auto value = [acceleration](const Sample& s) { return acceleration ? s.acceleration : s.speed; };
    Axis time, vertical;
    double tmin = a.samples.front().time, tmax = a.samples.back().time;
    double vmin = value(a.samples.front()), vmax = vmin;
    const auto scan = [&](const Record& r) {
        for (const auto& s : r.samples) {
            time.include(s.time);
            vertical.include(value(s));
            tmin = std::min(tmin, s.time);
            tmax = std::max(tmax, s.time);
            vmin = std::min(vmin, value(s));
            vmax = std::max(vmax, value(s));
        }
    };
    scan(a);
    if (b)
        scan(*b);
    time.range(tmin, tmax);
    vertical.range(vmin, vmax);
    const auto title = acceleration ? "已记录加速度" : "已记录速度";
    const auto unit = acceleration ? "m/s²" : "m/s";
    out << "<section><h2>" << title << " · " << unit << "</h2><p>真实 time_s（s）定位，各实验保留自己的采样时刻；连线仅连接相邻原始记录，不生成共同采样或误差。</p>";
    const auto legend = [&](const Record& r, char id) {
        const auto field = r.identity.grade ? (acceleration ? "acceleration_t_m_s2" : "speed_t_m_s") : (acceleration ? "acceleration_x_m_s2" : "speed_x_m_s");
        out << "<p class=legend>" << id << " · " << (id == 'A' ? "实线" : "虚线") << " · " << field << " · " << meaning(r.identity)
            << " · 时间 " << numeric(r.samples.front().time) << " → " << numeric(r.samples.back().time) << " s · " << r.samples.size() << " 点</p>";
    };
    legend(a, 'A');
    if (b)
        legend(*b, 'B');
    out << "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 920 350\" role=\"img\" aria-label=\"" << title << "，单位 " << unit << "，A 实线 B 虚线\">"
        << "<title>" << title << "，真实时间轴</title><rect x=\"0\" y=\"0\" width=\"920\" height=\"350\" fill=\"white\"/>";
    for (int i = 0; i <= 4; ++i) {
        const auto y = 36 + i * 60;
        out << "<path d=\"M86 " << y << " H880\" stroke=\"#d9e1e8\"/>";
    }
    out << "<path d=\"M86 36 V276 H880\" fill=\"none\" stroke=\"#374151\"/>";
    const auto series = [&](const Record& r, char id) {
        out << "<polyline fill=\"none\" stroke=\"" << (id == 'A' ? "#075985" : "#9a3412") << "\" stroke-width=\"2\"";
        if (id == 'B')
            out << " stroke-dasharray=\"7 5\"";
        out << " points=\"";
        for (const auto& s : r.samples)
            out << numeric(86 + 794 * time.fraction(s.time)) << ',' << numeric(276 - 240 * vertical.fraction(value(s))) << ' ';
        out << "\"/>";
        // Always mark endpoints, including single-point and constant series.
        for (const auto* s : {&r.samples.front(), &r.samples.back()})
            out << "<circle cx=\"" << numeric(86 + 794 * time.fraction(s->time)) << "\" cy=\"" << numeric(276 - 240 * vertical.fraction(value(*s)))
                << "\" r=\"4\" fill=\"" << (id == 'A' ? "#075985" : "white") << "\" stroke=\"" << (id == 'A' ? "#075985" : "#9a3412") << "\"><title>"
                << id << " · time_s=" << numeric(s->time) << " · " << numeric(value(*s)) << ' ' << unit << "</title></circle>";
    };
    series(a, 'A');
    if (b)
        series(*b, 'B');
    const auto valueLabel = [&](double v) {
        std::ostringstream label;
        label.imbue(std::locale::classic());
        label << std::setprecision(4) << v;
        out << "<text x=\"80\" y=\"" << numeric(280 - 240 * vertical.fraction(v))
            << "\" font-size=\"11\" text-anchor=\"end\">" << label.str() << "</text>";
    };
    valueLabel(vmin);
    if (vmax != vmin)
        valueLabel(vmax);
    // Labels report actual input extrema; padded constant-axis extents remain
    // display-only and are not computed by multiplying near-overflow values.
    out << "<text x=\"" << numeric(86 + 794 * time.fraction(tmin)) << "\" y=\"308\" font-size=\"12\">" << numeric(tmin) << "</text>";
    if (tmax != tmin)
        out << "<text x=\"" << numeric(86 + 794 * time.fraction(tmax)) << "\" y=\"308\" font-size=\"12\" text-anchor=\"end\">" << numeric(tmax) << "</text>";
    out << "<text x=\"480\" y=\"334\" text-anchor=\"middle\">time_s / s</text></svg>"
        << "<p class=muted>记录范围：" << numeric(vmin) << " → " << numeric(vmax) << ' ' << unit << "；常值或单点采用扩展显示范围，圆点标出端点。";
    if (a.identity.schema != (b ? b->identity.schema : a.identity.schema))
        out << " A/B 字段或模型定义不同，须结合各自坐标含义解读。";
    out << "</p></section>";
}
void render(std::ostream& out, const Record& a, const std::optional<Record>& b) {
    out.imbue(std::locale::classic());
    out << R"(<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; base-uri 'none'; form-action 'none'">
<title>实验记录 · 离线对比报告</title><style>
*{box-sizing:border-box}body{margin:0;background:#eef2f5;color:#172b3a;font:15px/1.6 system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:36px 24px}header{border-top:5px solid #075985;padding:24px 0}h1{font-size:32px;line-height:1.3;margin:8px 0}h2{font-size:21px;margin:0 0 12px}h3{font-size:16px}p{margin:10px 0}section{background:white;border:1px solid #d7e0e7;border-radius:8px;padding:24px;margin:20px 0;break-inside:avoid}table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid #e1e8ed;overflow-wrap:anywhere;white-space:pre-wrap}th{font-weight:600}thead{background:#f0f5f8}.notice,.state{border-left:4px solid #b45309;background:#fff8e8;padding:14px 18px;margin:18px 0}.muted{color:#526575;font-size:13px}.eyebrow{font-size:12px;letter-spacing:2px;color:#075985}.legend{font-size:13px;margin:4px 0}svg{width:100%;height:auto;display:block;margin-top:18px}pre{font:12px/1.6 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600;margin-top:18px}@media(max-width:640px){main{padding:18px 12px}section{padding:14px}h1{font-size:26px}th,td{padding:6px 4px}}@media print{body{background:white}main{max-width:none;padding:0}section{border-radius:0;box-shadow:none}details>pre{display:block}header{padding:12px 0}h1{font-size:26px}a{color:inherit}}
</style><main><header><div class="eyebrow">LOCAL EXPERIMENT RECORDS · REQ-022</div><h1>)";
    out << (b ? "A/B 实验对比报告" : "单实验记录报告") << "</h1><p>从已封存清单与 CSV 读取 · 本地离线查看 · 原始记录保持独立</p></header>"
        << "<div class=notice><strong>仅核查记录完整性与显示，未执行重算，未执行科学验证。</strong><p>字节数与 SHA-256 一致只说明此份记录与清单匹配。报告不签发 validated / replayed 结论，不提供整车精度、优劣排名或误差通过率。输入状态均为原始声明。</p></div>";
    chart(out, a, b, false);
    chart(out, a, b, true);
    configuration(out, a, b);
    details(out, a, 'A');
    if (b)
        details(out, *b, 'B');
    out << "<footer class=muted>字段、参数来源及科学状态以各输入记录为准。CSV 与清单仍需一同保留；本 HTML 不是重算结果或科学证据卡。</footer></main></html>";
}
struct Staging {
    fs::path directory, file;
    ~Staging() {
        std::error_code ignored;
        fs::remove(file, ignored);
        fs::remove(directory, ignored);
    }
};
} // namespace

void writeExperimentReport(const ExperimentReportRequest& request) {
    if (request.manifestA.empty() || request.outputHtml.empty() || (request.manifestB && request.manifestB->empty()))
        fail("A manifest and a new HTML output path are required");
    // symlink_status observes dangling links too. Atomic hard-link publication
    // below is the authoritative no-replace operation if another process races.
    if (fs::symlink_status(request.outputHtml).type() != fs::file_type::not_found)
        fail("HTML output already exists (inputs and aliases cannot be overwritten)");
    const auto a = load(request.manifestA);
    const auto b = request.manifestB ? std::make_optional(load(*request.manifestB)) : std::nullopt;
    const auto output = fs::absolute(request.outputHtml);
    const auto parent = fs::canonical(output.parent_path());
    if (!fs::is_directory(parent))
        fail("HTML output parent is not a directory");
    static std::atomic<unsigned long long> sequence{0};
    Staging staging;
    for (int attempt = 0; attempt < 100; ++attempt) {
        const auto candidate = parent / (".vehicle-report-stage-" + std::to_string(sequence.fetch_add(1)));
        if (fs::create_directory(candidate)) {
            staging.directory = candidate;
            staging.file = candidate / "report.html";
            break;
        }
    }
    if (staging.directory.empty())
        fail("cannot reserve a private report staging directory");
    std::ofstream stream;
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    stream.open(staging.file, std::ios::binary | std::ios::out | std::ios::trunc);
    render(stream, a, b);
    stream.flush();
    stream.close();
    std::error_code error;
    fs::create_hard_link(staging.file, parent / output.filename(), error);
    if (error)
        fail("cannot publish new HTML (destination exists, storage error, or filesystem lacks hard-link support)");
}
} // namespace vehicle::app
