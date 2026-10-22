#include "../adapters/params/baseline_params.hpp"
#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using namespace vehicle::params;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

template <class Exception, class F>
void throws(F action, const std::string& message) {
    try {
        action();
    } catch (const Exception&) {
        return;
    }
    throw std::runtime_error("expected exception: " + message);
}

const Entry& entry(const BaselineParams& params, std::string_view name) {
    const auto found = std::find_if(params.entries.begin(), params.entries.end(),
                                    [&](const auto& e) { return e.name == name; });
    require(found != params.entries.end(), "entry exists: " + std::string(name));
    return *found;
}

void near(const BaselineParams& params, std::string_view name, double expected, double tolerance = 1e-12) {
    const auto value = params.number(name);
    require(value && std::isfinite(*value) && std::abs(*value - expected) <= tolerance * std::abs(expected),
            "numeric value: " + std::string(name));
}

std::string fixture(std::string_view rows, std::string_view schema = "vehicle-baseline-params-1") {
    return "schema=" + std::string(schema) +
           "\nvehicle=Test vehicle\nmarket=US\nmodel_year=2024\nidentity_source=test fixture\n\n"
           "name\tvalue\tunit\tprovenance\tsource\n" +
           std::string(rows);
}

void rejected(std::string_view text, std::size_t line) {
    try {
        parseBaselineParams(text);
    } catch (const std::invalid_argument& e) {
        require(std::string_view(e.what()).starts_with("line " + std::to_string(line) + ":"),
                "format error reports correct line: " + std::string(e.what()));
        return;
    }
    throw std::runtime_error("expected format/rule rejection");
}

void baselineFilesValid() {
    const std::filesystem::path dir{VEHICLE_BASELINE_DIR};
    const auto teslaPath = dir / "tesla-model3-rwd-2024-us.params";
    const auto bmwPath = dir / "bmw-330i-sedan-rwd-2024-us.params";
    const auto tesla = loadBaselineParams(teslaPath);
    const auto bmw = loadBaselineParams(bmwPath);
    const std::vector<std::string> labels{"official_spec", "measured", "calibrated", "estimated", "assumed"};
    for (const auto* params : {&tesla, &bmw}) {
        require(params->schema == "vehicle-baseline-params-1" && params->market == "US" && params->modelYear == 2024,
                "frozen schema, market, model year");
        require(!params->identitySource.empty(), "identity source exists");
        require(entry(*params, "drive").value == "Rear-Wheel Drive", "identity is rear-wheel drive");
        std::size_t missing = 0;
        for (const auto& e : params->entries) {
            require(!e.unit.empty(), "unit always recorded");
            if (e.value) {
                require(std::find(labels.begin(), labels.end(), e.provenance) != labels.end() &&
                            !e.source.empty() && e.source != "-",
                        "present value has provenance and source");
                require(e.provenance == "official_spec", "only verified official rows in baseline files");
                if (e.unit != "text")
                    require(params->number(e.name).has_value(), "present number is finite");
            } else {
                ++missing;
                require(e.provenance == "-" && e.source == "-", "missing is not given a source label");
            }
        }
        const auto counts = params->provenanceSummary();
        require(missing > 0 && counts.at("missing") == missing, "missing fields explicitly counted");
        require(counts.size() == 6 && counts.at("official_spec") + missing == params->entries.size(),
                "all provenance counts accounted for");
        for (const auto& label : {"measured", "calibrated", "estimated", "assumed"})
            require(counts.at(label) == 0, "no fabricated non-official values");
        for (const auto& name : {"test_mass", "road_load_A", "road_load_B", "road_load_C"})
            require(!params->number(name), "owner inputs remain missing");
    }
    require(tesla.vehicle == "Tesla Model 3 RWD" && bmw.vehicle == "BMW 330i Sedan RWD", "vehicle names");
    require(tesla.entries.size() == 22 && tesla.provenanceSummary().at("missing") == 16, "Tesla row inventory");
    require(bmw.entries.size() == 25 && bmw.provenanceSummary().at("missing") == 18, "BMW row inventory");
    require(tesla.entries.front().name == "drive" && tesla.entries.back().name == "motor_peak_torque" &&
                bmw.entries.back().name == "torque_curve",
            "file order preserved");
    require(tesla.fileSha256 == vehicle::common::sha256File(teslaPath) &&
                bmw.fileSha256 == vehicle::common::sha256File(bmwPath),
            "hash includes original file bytes");
    for (const auto* params : {&tesla, &bmw}) {
        const auto id = params == &tesla ? "47909" : "46656";
        const std::string source = std::string("fueleconomy.gov vehicles.csv id=") + id +
                                   " sha256=33e3caeb63f7161b4d46036b6d3cb48f50d4497e23cdb3d0b2f7ec15b7ac770a (car-data/epa/vehicles.csv)";
        require(params->identitySource == source, "EPA identity provenance");
        for (const auto& e : params->entries)
            if (e.value)
                require(e.source.starts_with(source), "row has EPA record and archive hash");
    }
    require(entry(tesla, "transmission").value == "Automatic (A1)" &&
                entry(tesla, "motor_description").value == "192 kW ACPM 3-Phase",
            "Tesla EPA labels");
    near(tesla, "epa_motor_label_power", 192000);
    near(tesla, "epa_combined_consumption", 25.4472 * 3.6e6 / 160934.4, 1e-9);
    near(tesla, "epa_range", 272 * 1609.344);
    require(entry(tesla, "epa_combined_consumption").unit == "J/m", "consumption stored in SI");
    require(entry(bmw, "transmission").value == "Automatic (S8)" &&
                entry(bmw, "turbocharged").value == "yes" && entry(bmw, "fuel").value == "Premium",
            "BMW EPA labels");
    near(bmw, "gear_count", 8);
    near(bmw, "engine_displacement", 0.002);
    near(bmw, "cylinders", 4);
    throws<std::runtime_error>([&] { loadBaselineParams(dir / "nonexistent.params"); }, "unreadable file");
    throws<std::runtime_error>([&] { loadBaselineParams(dir); }, "directory read failure");

    std::string rows;
    for (const auto& label : labels)
        rows += label + "\t+2.5e1\t1\t" + label + "\tfixture\n";
    const auto text = fixture(rows);
    const auto parsed = parseBaselineParams(text);
    for (const auto& label : labels) {
        require(parsed.provenanceSummary().at(label) == 1, "each valid provenance accepted");
        near(parsed, label, 25);
    }
    require(parsed.provenanceSummary().at("missing") == 0, "no artificial missing entries");
    require(parsed.fileSha256 == vehicle::common::sha256(text), "parser hashes input");
    const auto commented = parseBaselineParams("# header comment\n" + text + "# trailing comment\n");
    require(commented.entries.size() == parsed.entries.size() && commented.fileSha256 != parsed.fileSha256,
            "comments ignored as rows but included in hash");
    std::string crlf;
    for (const char c : text)
        crlf += c == '\n' ? "\r\n" : std::string(1, c);
    require(parseBaselineParams(crlf).fileSha256 == vehicle::common::sha256(crlf), "CRLF hash uses original bytes");
}

void rejectMissingProvenance() {
    for (const auto* row : {
             "curb_mass\t1000\tkg\t-\tfixture\n",
             "curb_mass\t1000\tkg\tguess\tfixture\n",
             "curb_mass\t1000\tkg\tofficial_spec\t\n",
             "curb_mass\t1000\tkg\tofficial_spec\t \n",
             "curb_mass\t1000\tkg\tofficial_spec\t-\n",
             "curb_mass\tmissing\tkg\tassumed\t-\n",
             "curb_mass\tmissing\tkg\t-\tfixture\n",
             "curb_mass\tmissing\t\t-\t-\n",
             "curb_mass\tmissing\tm\t-\t-\n",
             "curb_mass\t1000\t\tassumed\tfixture\n",
             "curb_mass\t\tkg\tassumed\tfixture\n",
             "\t1000\tkg\tassumed\tfixture\n",
             "curb_mass\t1000\tkg\tassumed\n",
             "curb_mass\t1000\tkg\tassumed\tfixture\textra\n"})
        rejected(fixture(row), 8);
    for (const auto* value : {"nan", "NaN", "inf", "-inf", "Infinity", "1e999", "1000junk", "+-1"})
        rejected(fixture("curb_mass\t" + std::string(value) + "\tkg\tassumed\tfixture\n"), 8);
    rejected(fixture("curb_mass\tmissing\tkg\t-\t-\ncurb_mass\t1000\tkg\tassumed\tfixture\n"), 9);
    rejected(fixture("curb_mass\tmissing\tkg\t-\t-\n", "vehicle-baseline-params-2"), 1);
    rejected("", 1);
    rejected("schema=vehicle-baseline-params-1\n\n", 2);
    rejected("schema=vehicle-baseline-params-1\nschema=vehicle-baseline-params-1\n", 2);
    rejected("unexpected=value\n", 1);
    rejected("vehicle= \n", 1);
    rejected("model_year=2024.5\n", 1);
    rejected("model_year=nan\n", 1);
    rejected(fixture(""), 8);
    auto badTable = fixture("curb_mass\tmissing\tkg\t-\t-\n");
    badTable.replace(badTable.find("name\tvalue"), 10, "name,value");
    rejected(badTable, 7);
}

void missingNotDefaulted() {
    const auto params = parseBaselineParams(fixture(
        "curb_mass\tmissing\tkg\t-\t-\n"
        "tire_size\tmissing\ttext\t-\t-\n"
        "road_load_A\t0\tN\tassumed\tfixture\n"
        "drive\tRear-Wheel Drive\ttext\tofficial_spec\tfixture\n"));
    require(!params.number("curb_mass"), "missing number returns nullopt, not zero");
    require(!entry(params, "curb_mass").value, "missing stored as nullopt, not a string");
    require(!params.number("tire_size"), "missing text stays missing");
    require(params.number("road_load_A") == 0.0, "explicit numeric zero is not missing");
    throws<std::invalid_argument>([&] { params.number("unknown_name"); }, "unknown name must throw");
    throws<std::invalid_argument>([&] { params.number("drive"); }, "text must not become a number");
    const auto counts = params.provenanceSummary();
    require(counts.at("missing") == 2 && counts.at("assumed") == 1 && counts.at("official_spec") == 1,
            "missing counted independently from provenance");
}

struct Case {
    std::string_view name;
    void (*run)();
};
constexpr Case cases[]{{"params.baseline_files_valid", baselineFilesValid},
                       {"params.reject_missing_provenance", rejectMissingProvenance},
                       {"params.missing_not_defaulted", missingNotDefaulted}};
} // namespace

int main(int argc, char** argv) {
    int failures = 0;
    bool selected = false;
    for (const auto& c : cases) {
        if (argc == 2 && c.name != argv[1])
            continue;
        selected = true;
        try {
            c.run();
            std::cout << "PASS " << c.name << '\n';
        } catch (const std::exception& e) {
            ++failures;
            std::cerr << "FAIL " << c.name << ": " << e.what() << '\n';
        }
    }
    if (!selected) {
        std::cerr << "Unknown params test\n";
        return 2;
    }
    return failures ? 1 : 0;
}
