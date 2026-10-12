#include "baseline_params.hpp"
#include "vehicle/manifest.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <fstream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <utility>

namespace vehicle::params {
namespace {
constexpr std::array<std::string_view, 5> labels{
    "official_spec", "measured", "calibrated", "estimated", "assumed"};
constexpr std::array<std::string_view, 5> headerKeys{
    "schema", "vehicle", "market", "model_year", "identity_source"};

// Schema-1 known fields retain their expected SI unit even when missing.
const std::map<std::string_view, std::string_view> expectedUnits{
    {"drive", "text"},
    {"transmission", "text"},
    {"motor_description", "text"},
    {"rear_motor_rated_power", "W"},
    {"epa_combined_consumption", "J/m"},
    {"epa_range", "m"},
    {"curb_mass", "kg"},
    {"test_mass", "kg"},
    {"wheelbase", "m"},
    {"front_track", "m"},
    {"rear_track", "m"},
    {"cg_height", "m"},
    {"front_axle_load_fraction", "1"},
    {"drag_area_CdA", "m2"},
    {"tire_size", "text"},
    {"tire_rolling_radius", "m"},
    {"road_load_A", "N"},
    {"road_load_B", "N*s/m"},
    {"road_load_C", "N*s2/m2"},
    {"final_drive_ratio", "1"},
    {"battery_usable_energy", "J"},
    {"motor_peak_torque", "N*m"},
    {"gear_count", "1"},
    {"engine_displacement", "m3"},
    {"cylinders", "1"},
    {"turbocharged", "text"},
    {"fuel", "text"},
    {"gear_ratios", "text"},
    {"engine_peak_power", "W"},
    {"engine_peak_torque", "N*m"},
    {"torque_curve", "text"}};

[[noreturn]] void fail(std::size_t line, const std::string& message) {
    throw std::invalid_argument("line " + std::to_string(line) + ": " + message);
}

bool nonempty(std::string_view text) {
    return text.find_first_not_of(" \t\r\n") != std::string_view::npos;
}

std::optional<double> finiteNumber(std::string_view text) {
    // from_chars is locale-independent; explicitly allow a leading plus.
    if (text.starts_with('+')) {
        text.remove_prefix(1);
        if (text.starts_with('-'))
            return std::nullopt;
    }
    if (text.empty())
        return std::nullopt;
    double value = 0;
    const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    if (result.ec != std::errc{} || result.ptr != text.data() + text.size() || !std::isfinite(value))
        return std::nullopt;
    return value;
}

std::vector<std::string> columns(std::string_view line) {
    std::vector<std::string> fields;
    for (;;) {
        const auto tab = line.find('\t');
        fields.emplace_back(line.substr(0, tab));
        if (tab == std::string_view::npos)
            return fields;
        line.remove_prefix(tab + 1);
    }
}
} // namespace

std::map<std::string, std::size_t> BaselineParams::provenanceSummary() const {
    std::map<std::string, std::size_t> counts{{"missing", 0}};
    for (const auto label : labels)
        counts.emplace(label, 0);
    for (const auto& entry : entries)
        ++counts.at(entry.value ? entry.provenance : "missing");
    return counts;
}

std::optional<double> BaselineParams::number(std::string_view name) const {
    const auto entry = std::find_if(entries.begin(), entries.end(),
                                    [&](const auto& e) { return e.name == name; });
    if (entry == entries.end())
        throw std::invalid_argument("unknown parameter: " + std::string(name));
    if (!entry->value)
        return std::nullopt;
    const auto value = finiteNumber(*entry->value);
    if (entry->unit == "text" || !value)
        throw std::invalid_argument("non-numeric parameter: " + std::string(name));
    return value;
}

BaselineParams parseBaselineParams(std::string_view text) {
    BaselineParams result;
    std::map<std::string, std::string> headers;
    std::set<std::string> names;
    std::istringstream input{std::string(text)};
    std::string line;
    std::size_t lineNumber = 0;
    bool inTable = false;
    bool hasTableHeader = false;
    while (std::getline(input, line)) {
        ++lineNumber;
        if (!line.empty() && line.back() == '\r')
            line.pop_back();
        if (line.find('\0') != std::string::npos || line.find('\r') != std::string::npos)
            fail(lineNumber, "invalid control character");
        if (line.starts_with('#'))
            continue;
        if (!inTable) {
            if (line.empty()) {
                for (const auto key : headerKeys)
                    if (!headers.contains(std::string(key)))
                        fail(lineNumber, "missing header " + std::string(key));
                inTable = true;
                continue;
            }
            const auto equal = line.find('=');
            if (equal == std::string::npos)
                fail(lineNumber, "expected key=value header");
            const auto key = line.substr(0, equal);
            const auto value = line.substr(equal + 1);
            if (std::find(headerKeys.begin(), headerKeys.end(), key) == headerKeys.end())
                fail(lineNumber, "unknown header " + key);
            if (!nonempty(value))
                fail(lineNumber, "empty header " + key);
            if (!headers.emplace(key, value).second)
                fail(lineNumber, "duplicate header " + key);
            if (key == "schema" && value != "vehicle-baseline-params-1")
                fail(lineNumber, "unknown schema " + value);
            if (key == "model_year") {
                const auto parsed = std::from_chars(value.data(), value.data() + value.size(), result.modelYear);
                if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size() || result.modelYear <= 0)
                    fail(lineNumber, "model_year must be a positive integer");
            }
            continue;
        }
        if (line.empty())
            continue;
        if (!hasTableHeader) {
            if (line != "name\tvalue\tunit\tprovenance\tsource")
                fail(lineNumber, "expected TSV header name/value/unit/provenance/source");
            hasTableHeader = true;
            continue;
        }
        const auto fields = columns(line);
        if (fields.size() != 5)
            fail(lineNumber, "expected five TSV columns");
        Entry entry{fields[0], std::nullopt, fields[2], fields[3], fields[4]};
        if (!nonempty(entry.name) || !nonempty(entry.unit))
            fail(lineNumber, "name and unit must be non-empty");
        if (!names.insert(entry.name).second)
            fail(lineNumber, "duplicate parameter " + entry.name);
        const auto expected = expectedUnits.find(entry.name);
        if (expected != expectedUnits.end() && entry.unit != expected->second)
            fail(lineNumber, "expected unit " + std::string(expected->second) + " for " + entry.name);
        if (fields[1] == "missing") {
            if (entry.provenance != "-" || entry.source != "-")
                fail(lineNumber, "missing value requires provenance=- and source=-");
        } else {
            if (!nonempty(fields[1]))
                fail(lineNumber, "empty value; use missing explicitly");
            if (std::find(labels.begin(), labels.end(), entry.provenance) == labels.end())
                fail(lineNumber, "invalid provenance " + entry.provenance);
            if (!nonempty(entry.source) || entry.source == "-")
                fail(lineNumber, "present value requires a source reference");
            if (entry.unit != "text" && !finiteNumber(fields[1]))
                fail(lineNumber, "numeric value must be finite and fully parsed");
            entry.value = fields[1];
        }
        result.entries.push_back(std::move(entry));
    }
    if (!inTable || !hasTableHeader || result.entries.empty())
        fail(lineNumber + 1, "incomplete parameter file");
    result.schema = headers.at("schema");
    result.vehicle = headers.at("vehicle");
    result.market = headers.at("market");
    result.identitySource = headers.at("identity_source");
    result.fileSha256 = vehicle::app::sha256(text);
    return result;
}

BaselineParams loadBaselineParams(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input)
        throw std::runtime_error("cannot open baseline parameters: " + path.string());
    std::string bytes;
    std::array<char, 8192> buffer{};
    while (input.read(buffer.data(), buffer.size()) || input.gcount() > 0)
        bytes.append(buffer.data(), static_cast<std::size_t>(input.gcount()));
    if (!input.eof() || input.bad())
        throw std::runtime_error("cannot read baseline parameters: " + path.string());
    return parseBaselineParams(bytes);
}

} // namespace vehicle::params
