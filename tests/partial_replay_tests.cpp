#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/manifest.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

// REQ-011 / DES-006: same-build reproduction only, not vehicle validation.
namespace {
using namespace vehicle;
using namespace vehicle::app;
namespace fs = std::filesystem;

void require(bool condition, const std::string& message) {
    if (!condition)
        throw std::runtime_error(message);
}
fs::path scratch(const std::string& name) {
    const auto directory = fs::temp_directory_path() / ("vehicle-partial-" + name);
    fs::remove_all(directory);
    fs::create_directories(directory);
    return directory;
}
std::vector<std::string> lines(const fs::path& file) {
    std::ifstream input(file);
    require(input.is_open(), "test input open");
    std::vector<std::string> result;
    for (std::string line; std::getline(input, line);)
        result.push_back(line);
    require(!input.bad(), "test input read");
    return result;
}
void seal(const RunRequest& request, const fs::path& csv, const std::vector<AuditEvent>& events = {}) {
    auto manifest = describe(request, "desktop");
    require(manifest.options == frozenOptions(request), "describe freezes the actual request including maps");
    manifest.events = events;
    manifest.replayable = true;
    attachCsv(manifest, csv);
    writeManifest(manifest, manifestPathFor(csv));
}
RunSummary prefix(RunRequest request, std::uint64_t count, const std::string& name) {
    const auto directory = scratch(name);
    request.stopAfterSteps.reset();
    const auto full = runToCsv(request, directory / "full.csv");
    request.stopAfterSteps = count;
    const auto partial = runToCsv(request, directory / "run.csv");
    require(partial.acceptedSteps == count && full.acceptedSteps >= count, "accepted-step boundary");
    const auto fullLines = lines(directory / "full.csv"), partialLines = lines(directory / "run.csv");
    const auto columns = std::find_if(partialLines.begin(), partialLines.end(), [](const auto& line) {
        return !line.starts_with("#");
    });
    require(columns != partialLines.end(), "CSV column header");
    const auto headers = static_cast<std::size_t>(columns - partialLines.begin()) + 1;
    require(partialLines.size() == headers + count + 1, "initialization plus N rows");
    require(fullLines.size() >= partialLines.size() &&
                std::equal(partialLines.begin(), partialLines.end(), fullLines.begin()),
            "partial CSV including frozen headers must equal full CSV prefix");
    seal(request, directory / "run.csv");
    const auto path = manifestPathFor(directory / "run.csv");
    const auto m = readManifest(path);
    require(parseOptions(m.options).stopAfterSteps == count, "manifest cutoff survives roundtrip");
    const auto result = replay(path);
    require(result.passed && result.structureMatches && result.rows == count + 1 &&
                result.maxNormalizedDifference == 0,
            "exact prefix replay within 1e-6");
    return partial;
}

void zero() {
    for (const auto& model : {"legacy", "extended"}) {
        auto request = parseOptions({{"--model", model}, {"--duration", "0.003"}, {"--initial-speed", "7"}});
        const auto result = prefix(request, 0, "zero-" + std::string(model));
        require(result.simulatedTimeS == 0 && result.finalSpeedMps == 7, "N=0 preserves initialization");
    }
}
void partialPrefix() {
    for (const auto& model : {"legacy", "extended"}) {
        const auto request = parseOptions({{"--model", model}, {"--duration", "0.02"}, {"--mass-kg", "1873.1234567890123"}});
        const auto result = prefix(request, 7, "prefix-" + std::string(model));
        require(result.simulatedTimeS == 0.007, "partial time, original duration untouched");
    }
}
void hotIce() {
    const auto request = parseOptions({{"--model", "extended"}, {"--powertrain", "combustion"}, {"--duration", "3"}, {"--initial-speed", "20"}, {"--mass-kg", "1732.1234567890123"}, {"--initial-engine-temperature-k", "398.15123456789"}, {"--initial-tire-temperature-k", "368.15123456789"}});
    ExtendedExperiment probe(request.extended);
    bool cut = false;
    int maximumGear = 1;
    for (int i = 0; i < 2100; ++i) {
        probe.step();
        cut = cut || probe.snapshot().shiftPhase == ShiftPhase::TorqueCut;
        maximumGear = std::max(maximumGear, probe.snapshot().gear);
    }
    require(cut && maximumGear > 1, "hot prefix actually crosses shift events");
    prefix(request, 2100, "hot-ice");
}
void braking() {
    for (const auto& model : {"legacy", "extended"}) {
        // Headwind exercises the existing explicit zero-speed event; without
        // it the extended model's regularized passive stop is asymptotic.
        const auto request = parseOptions({{"--model", model}, {"--duration", "2"}, {"--initial-speed", "5"}, {"--throttle", "0"}, {"--brake", "0.8"}, {"--wind", "-20"}});
        const auto result = prefix(request, 1500, "brake-" + std::string(model));
        require(result.finalSpeedMps == 0, "prefix includes braking-to-rest");
    }
}
void lateralCrosswind() {
    const auto request = parseOptions({{"--model", "extended"}, {"--duration", "0.3"}, {"--initial-speed", "18"}, {"--steer-rad", "0.069813170079773182"}, {"--crosswind", "12"}, {"--ambient-k", "300.15123456789"}, {"--road-temperature-k", "299.15123456789"}, {"--payload", "131.12"}, {"--tire-pressure-pa", "244123.4567890123"}});
    ExtendedExperiment probe(request.extended);
    for (int i = 0; i < 200; ++i)
        probe.step();
    require(probe.snapshot().headingRad != 0 && probe.snapshot().lateralPositionM != 0, "lateral prefix active");
    prefix(request, 200, "lateral-crosswind");
}
void clippedTerminal() {
    for (const auto& model : {"legacy", "extended"}) {
        const auto request = parseOptions({{"--model", model}, {"--duration", "0.0025"}});
        prefix(request, 2, "before-clip-" + std::string(model));
        const auto terminal = prefix(request, 3, "clip-" + std::string(model));
        require(terminal.simulatedTimeS == 0.0025, "third step is clipped, original duration retained");
    }
}
void tinyTerminalReplay() {
    for (const auto& duration : {"0.0010000000005", "5e-13"}) {
        const auto request = parseOptions({{"--model", "extended"}, {"--powertrain", "electric"}, {"--initial-speed", "20"}, {"--throttle", "0"}, {"--rolling-coefficient", "0"}, {"--drag-area-m2", "0"}, {"--accessory", "0"}, {"--duration", duration}, {"--step-s", ".001"}});
        const std::uint64_t steps = request.config.durationS > .001 ? 2 : 1;
        const auto summary = prefix(request, steps, std::string("tiny-") + duration);
        require(summary.simulatedTimeS == request.config.durationS, "tiny replay exact request endpoint");
        const auto csv = fs::temp_directory_path() / (std::string("vehicle-partial-tiny-") + duration) / "run.csv";
        double previous = -1;
        std::size_t count = 0;
        for (const auto& line : lines(csv)) {
            if (line.empty() || line[0] == '#' || line.starts_with("time_s"))
                continue;
            const double time = std::stod(line.substr(0, line.find(',')));
            require(time > previous, "record times strictly increase including tiny last interval");
            previous = time;
            ++count;
        }
        require(count == steps + 1 && previous == request.config.durationS, "one row per public commit");
    }
}
void oldManifest() {
    const auto directory = scratch("old");
    const Options oldOptions{{"--model", "extended"}, {"--duration", "0.005"}, {"--ambient", "21"}, {"--steer", "2"}};
    const auto request = parseOptions(oldOptions);
    const auto csv = directory / "old.csv";
    runToCsv(request, csv);
    auto m = describe(request, "cli");
    m.options = oldOptions; // Old aliases, no cutoff, no canonical SI fields.
    m.replayable = true;
    attachCsv(m, csv);
    const auto path = manifestPathFor(csv);
    writeManifest(m, path);
    const auto content = lines(path);
    {
        std::ofstream output(path);
        for (const auto& line : content)
            if (line.find("\"events\"") == std::string::npos)
                output << line << '\n';
    }
    require(readManifest(path).events.empty(), "old manifests have no events");
    require(!parseOptions(readManifest(path).options).stopAfterSteps, "old full-run semantics");
    const auto result = replay(path);
    require(result.passed && result.rows == 6, "old manifest still replays");
}
RunRequest mappedRequest(const fs::path& map) {
    const auto path = map.u8string();
    return parseOptions({{"--model", "extended"},
                         {"--aeromap", std::string(path.begin(), path.end())},
                         {"--aero-policy", "exploratory"},
                         {"--ride-height-m", "0.15"},
                         {"--duration", "0.0125"},
                         {"--initial-speed", "20"},
                         {"--wind", "3"},
                         {"--crosswind", "2"},
                         {"--steer-rad", "0.017453292519943295"}});
}
void mappedPartial() {
    const auto directory = scratch("mapped-input");
    const auto map = directory / fs::path(std::u8string(u8"平面 图.aeromap"));
    fs::copy_file(VEHICLE_PLANAR_MAP, map);
    auto request = mappedRequest(map);
    request.extended.base.stepS = 0.002; // actual extended config, not the stale CLI input
    request.extended.gearRatios[0] = std::nextafter(4.8, 5.0);
    const auto options = frozenOptions(request);
    const auto parsed = parseOptions(options);
    require(frozenOptions(parsed) == options && parsed.config.stepS == 0.002 &&
                parsed.extended.gearRatios[0] == request.extended.gearRatios[0] &&
                parsed.aeromap->path == request.aeromap->path &&
                parsed.aeromap->sha256 == request.aeromap->sha256,
            "canonical SI snapshot retains exact fields and Unicode frozen map identity");
    for (const std::uint64_t count : {0, 4, 7}) {
        const auto name = "mapped-prefix-" + std::to_string(count);
        const auto summary = prefix(request, count, name);
        require(summary.stepS == 0.002, "summary uses actual extended public step");
        const auto csv = fs::temp_directory_path() / ("vehicle-partial-" + name) / "run.csv";
        request.stopAfterSteps = count;
        seal(request, csv, {{0, 0, "Reset"}, {summary.simulatedTimeS, count, "Pause"}});
        const auto manifest = readManifest(manifestPathFor(csv));
        require(manifest.manifestSchema == "vehicle-experiment-manifest-2" &&
                    manifest.csvSchema == mappedCsvSchema && manifest.integrator == mappedIntegrator &&
                    manifest.modelVersion == mappedModelVersion &&
                    manifest.parameterProvenance == "assumed" && manifest.scientificValidation == "unvalidated" &&
                    manifest.aeromap->sha256 == request.aeromap->sha256 && manifest.events.size() == 2,
                "schema 2 versions, provenance, map and audit survive together");
        require(replay(manifestPathFor(csv)).passed, "schema 2 prefix with audit reproduces");
        require((count == 7) == (manifest.executionStatus == "completed"), "clipped final boundary status");
    }
    // No chart/file default may replace a missing required frozen height.
    request.aeromap->rideHeightM.reset();
    bool rejected = false;
    try {
        frozenOptions(request);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "frozen map height missing is an error");
}
void mappedOldManifest() {
    const auto directory = scratch("mapped-old");
    const auto request = mappedRequest(VEHICLE_PLANAR_MAP);
    const auto csv = directory / "old.csv";
    runToCsv(request, csv);
    auto manifest = describe(request, "cli");
    manifest.options = request.frozenOptions; // old aliases/minimal schema 2 options
    manifest.replayable = true;
    attachCsv(manifest, csv);
    const auto path = manifestPathFor(csv);
    writeManifest(manifest, path);
    const auto content = lines(path);
    {
        std::ofstream output(path);
        for (const auto& line : content)
            if (line.find("\"events\"") == std::string::npos)
                output << line << '\n';
    }
    const auto old = readManifest(path);
    require(old.events.empty() && !parseOptions(old.options).stopAfterSteps,
            "pre-extension schema 2 remains a full run with no audit");
    require(replay(path).passed, "old schema 2 without audit/cutoff still replays");
}
void unreachable() {
    const auto directory = scratch("unreachable");
    for (const auto& model : {"legacy", "extended"}) {
        auto request = parseOptions({{"--model", model}, {"--duration", "0.0025"}, {"--stop-after-steps", "4"}});
        const auto csv = directory / (std::string(model) + ".csv");
        bool rejected = false;
        try {
            runToCsv(request, csv);
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected && !fs::exists(csv), "unreachable N rejected before output creation");
    }
    for (const auto& value : {"-1", "+1", "1.5", "1e2", "", "nan", "18446744073709551616"}) {
        bool rejected = false;
        try {
            parseOptions({{"--stop-after-steps", value}});
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, "cutoff must be an exact uint64 integer");
    }
    bool duplicate = false;
    try {
        parseOptions({{"--stop-after-steps", "0"}, {"--stop-after-steps", "0"}});
    } catch (const std::invalid_argument&) {
        duplicate = true;
    }
    require(duplicate, "duplicate cutoff rejected");
    auto request = parseOptions({{"--duration", "0.0025"}, {"--stop-after-steps", "18446744073709551615"}});
    bool rejected = false;
    try {
        runToCsv(request, directory / "huge.csv");
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected && !fs::exists(directory / "huge.csv"), "huge N does not overflow to success");
}
void frozenPrecision() {
    auto request = parseOptions({{"--model", "extended"}, {"--powertrain", "combustion"}, {"--mass-kg", "1732.1234567890123"}, {"--duration", "0.02"}, {"--initial-engine-temperature-k", "398.15123456789"}, {"--initial-tire-temperature-k", "368.15123456789"}, {"--ambient-k", "301.1234567890123"}, {"--road-temperature-k", "298.1234567890123"}, {"--steer-rad", "0.037123456789012345"}, {"--tire-pressure-pa", "244123.4567890123"}});
    request.extended.base.wheelRadiusM = std::nextafter(0.32, 1.0);
    request.extended.gearRatios[0] = std::nextafter(4.8, 5.0);
    request.extended.lateralAssumed.frontAxleToCgM = std::nextafter(1.2, 2.0);
    request.stopAfterSteps = 9;
    const auto options = frozenOptions(request);
    const auto parsed = parseOptions(options);
    require(frozenOptions(parsed) == options, "every canonical frozen field roundtrips losslessly");
    require(parsed.config.massKg == request.extended.base.massKg &&
                parsed.extended.initialEngineTemperatureK == request.extended.initialEngineTemperatureK &&
                parsed.extended.initialTireTemperatureK == request.extended.initialTireTemperatureK &&
                parsed.extended.steerAngleRad == request.extended.steerAngleRad &&
                parsed.extended.tirePressurePa == request.extended.tirePressurePa,
            "SI values, not lossy reverse display-unit conversions");
    prefix(parsed, 9, "precision");
}

template <class Backend, class Writer>
void scheduled(Backend experiment, Writer& writer, const RunRequest& request, const fs::path& csv, bool mixed) {
    const auto motion = [&]() {
        if constexpr (std::is_same_v<Backend, Experiment>)
            return experiment.snapshot();
        else
            return experiment.snapshot().motion;
    };
    std::vector<AuditEvent> events{{0, 0, "Reset"}};
    std::uint64_t accepted = 0;
    const auto audit = [&](const char* command) { events.push_back({motion().timeS, accepted, command}); };
    writer.write(experiment.snapshot());
    experiment.start();
    audit("Start");
    experiment.pause();
    audit("Pause");
    while (accepted < *request.stopAfterSteps) {
        if (mixed && accepted % 7 == 1) {
            experiment.start();
            audit("Start");
        } else if (mixed && accepted % 7 == 0) {
            experiment.pause();
            audit("Pause");
        }
        const bool singleStep = motion().status != RunStatus::Running;
        experiment.step();
        ++accepted;
        writer.write(experiment.snapshot());
        if (singleStep)
            audit("Step");
    }
    experiment.pause();
    audit("Pause");
    writer.close();
    seal(request, csv, events);
    const auto path = manifestPathFor(csv);
    const auto m = readManifest(path);
    require(m.events.size() == events.size(), "all audit events roundtrip");
    for (std::size_t i = 0; i < events.size(); ++i)
        require(m.events[i].command == events[i].command && m.events[i].simTimeS == events[i].simTimeS &&
                    m.events[i].acceptedStep == events[i].acceptedStep,
                "audit time, step and command roundtrip");
    require(replay(path).passed, "pure step / mixed pause-run schedule reproduces same prefix");
    auto changedAudit = m;
    changedAudit.events = {{0, 0, "Reset"}, {0, 0, "Start"}, {motion().timeS, accepted, "Pause"}};
    writeManifest(changedAudit, path);
    require(replay(path).passed, "audit events are not simulation inputs");
    changedAudit.events.push_back({0, 0, "Step"});
    bool rejected = false;
    try {
        writeManifest(changedAudit, path);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "non-monotone audits rejected, never silently dropped");
}
void auditScheduling() {
    for (const auto& model : {"legacy", "extended"})
        for (const bool mixed : {false, true}) {
            const auto directory = scratch(std::string("schedule-") + model + (mixed ? "-mixed" : "-step"));
            const auto csv = directory / "scheduled.csv";
            const auto request = parseOptions({{"--model", model}, {"--duration", "0.09"}, {"--stop-after-steps", "70"}});
            if (request.extendedModel) {
                storage::ExtendedCsvWriter writer(csv, request.extended);
                scheduled(ExtendedExperiment(request.extended), writer, request, csv, mixed);
            } else {
                storage::CsvWriter writer(csv, request.config);
                scheduled(Experiment(request.config), writer, request, csv, mixed);
            }
        }
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 2)
            throw std::invalid_argument("usage: vehicle_partial_replay_tests <case>");
        const std::string name = argv[1];
        if (name == "stop_zero")
            zero();
        else if (name == "partial_prefix")
            partialPrefix();
        else if (name == "hot_ice_shifts")
            hotIce();
        else if (name == "braking_rest_replay")
            braking();
        else if (name == "lateral_crosswind_replay")
            lateralCrosswind();
        else if (name == "clipped_terminal_replay")
            clippedTerminal();
        else if (name == "tiny_terminal_replay")
            tinyTerminalReplay();
        else if (name == "old_manifest_replay")
            oldManifest();
        else if (name == "mapped_partial_replay")
            mappedPartial();
        else if (name == "mapped_old_manifest_replay")
            mappedOldManifest();
        else if (name == "unreachable_steps")
            unreachable();
        else if (name == "frozen_precision")
            frozenPrecision();
        else if (name == "audit_scheduling")
            auditScheduling();
        else
            throw std::invalid_argument("unknown test case: " + name);
        std::cout << name << " passed (reproducibility only; unvalidated)\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "FAILED: " << error.what() << '\n';
        return 1;
    }
}
