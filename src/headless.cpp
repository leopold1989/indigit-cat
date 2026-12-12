#include "cli/prototype_commands.hpp"
#include "cycle_import.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/dynamic_recording.hpp"
#include "vehicle/experiment_report.hpp"
#include "vehicle/paired_experiment.hpp"
#include "vehicle/prototype_report.hpp"
#include <charconv>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

namespace {
double cycleNumber(std::string_view text, std::string_view option) {
    if (!text.empty() && text.front() == '+') {
        text.remove_prefix(1);
        if (!text.empty() && (text.front() == '+' || text.front() == '-'))
            throw std::invalid_argument("Invalid numeric sign for " + std::string(option));
    }
    double value = 0;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), value);
    if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() || !std::isfinite(value))
        throw std::invalid_argument("Invalid finite number for " + std::string(option));
    return value;
}

vehicle::cycle::RoadLoad cycleRoadLoad(std::string_view text, double mass) {
    const auto first = text.find(','), second = text.find(',', first == std::string_view::npos ? 0 : first + 1);
    if (first == std::string_view::npos || second == std::string_view::npos ||
        text.find(',', second + 1) != std::string_view::npos)
        throw std::invalid_argument("--road-load requires exactly A,B,C in SI");
    return {cycleNumber(text.substr(0, first), "--road-load A"),
            cycleNumber(text.substr(first + 1, second - first - 1), "--road-load B"),
            cycleNumber(text.substr(second + 1), "--road-load C"), mass};
}

template <class Character>
std::string asciiArgument(const Character* argument) {
    std::string result;
    for (; *argument; ++argument) {
        const auto value = static_cast<unsigned long>(*argument);
        if (value > 127)
            throw std::invalid_argument("Options and numeric values must be ASCII");
        result.push_back(static_cast<char>(value));
    }
    return result;
}

template <class Character>
bool isToken(const Character* value, std::string_view token) {
    std::size_t i = 0;
    while (value[i] && i < token.size() && value[i] == static_cast<Character>(token[i]))
        ++i;
    return i == token.size() && !value[i];
}

// Called only after the mode-specific check has rejected empty values.
template <class Character>
void takePath(std::filesystem::path& path, const std::string& option, const Character* value) {
    if (!path.empty())
        throw std::invalid_argument("Duplicate " + option);
    path = std::filesystem::path(value);
}

enum class ConfiguredModel { Prototype,
                             Dynamic };

template <class Character>
int runConfigured(int argc, Character** argv, ConfiguredModel mode) {
    const bool prototype = mode == ConfiguredModel::Prototype;
    const std::string_view model = prototype ? "prototype" : "dynamic";
    const std::string_view configOption = prototype ? "--prototype-config" : "--dynamic-config";
    std::filesystem::path config, output;
    bool haveModel = false;
    for (int i = 1; i < argc; ++i) {
        const auto option = asciiArgument(argv[i]);
        if (option != "--model" && option != configOption && option != "--output")
            throw std::invalid_argument((prototype ? "Prototype run forbids option " : "Dynamic intent forbids option ") + option);
        if (++i >= argc || !*argv[i])
            throw std::invalid_argument((prototype ? "Missing prototype value for " : "Missing dynamic value for ") + option);
        if (option == "--model") {
            if (haveModel || !isToken(argv[i], model))
                throw std::invalid_argument(prototype ? "--model prototype required exactly once" : "--model dynamic required exactly once");
            haveModel = true;
        } else {
            takePath(option == configOption ? config : output, option, argv[i]);
        }
    }
    if (!haveModel || config.empty() || output.empty())
        throw std::invalid_argument(prototype ? "Prototype run requires --model prototype --prototype-config path --output new.csv"
                                              : "Dynamic run requires --model dynamic --dynamic-config path --output path");
    if (prototype) {
        vehicle::cli::runPrototype(config, output);
        return 0;
    }
    auto prepared = vehicle::app::prepareDynamic(config);
    const auto summary = vehicle::app::runDynamicToCsv(prepared, output);
    std::cout << "Completed dynamic recording; scientific_validation=unvalidated; t=" << summary.simulatedTimeS << '\n';
    return 0;
}

enum class PrototypeFiles { Study,
                            Report,
                            Bundle };

template <class Character>
int runPrototypeFiles(int argc, Character** argv, PrototypeFiles mode) {
    const bool study = mode == PrototypeFiles::Study;
    const bool report = mode == PrototypeFiles::Report;
    const std::string inputOption = study ? "--prototype-study" : report ? "--prototype-report"
                                                                         : "--prototype-bundle";
    const std::string outputOption = report ? "--report-output" : "--output-dir";
    std::filesystem::path input, output;
    for (int i = 1; i < argc; ++i) {
        const auto option = asciiArgument(argv[i]);
        if (option != inputOption && option != outputOption)
            throw std::invalid_argument((study ? "Prototype study forbids option " : "Prototype package mode forbids option ") + option);
        if (++i >= argc || !*argv[i])
            throw std::invalid_argument((study ? "Missing prototype study value for " : "Missing prototype package value for ") + option);
        takePath(option == inputOption ? input : output, option, argv[i]);
    }
    if (input.empty() || output.empty()) {
        if (study)
            throw std::invalid_argument("Prototype study requires --prototype-study path --output-dir NEW_DIR");
        throw std::invalid_argument("Prototype package requires " + inputOption + " path and " + outputOption + " path");
    }
    if (study) {
        vehicle::cli::runPrototypeStudy(input, output);
    } else if (report) {
        vehicle::prototype::writePrototypeReport({input, output});
        std::cout << "Prototype report published after manifest and artifact "
                     "integrity checks; scientific_acceptance=EXCLUDED.\n";
    } else {
        vehicle::prototype::writePrototypeReportBundle({input, output});
        std::cout << "Prototype report bundle published; "
                     "scientific_acceptance=EXCLUDED; replayable=integrity-bound.\n";
    }
    return 0;
}

template <class Character>
int runPaired(int argc, Character** argv) {
    vehicle::app::PairRequest request;
    vehicle::app::Options common;
    std::filesystem::path directory;
    std::set<std::string> seen;
    std::set<std::string> physicalFields;
    for (int i = 1; i < argc; ++i) {
        const auto key = asciiArgument(argv[i]);
        if (!seen.insert(key).second)
            throw std::invalid_argument("Duplicate paired option " + key);
        const auto canonical = key == "--steer" ? "--steer-rad" : key == "--tire-pressure" ? "--tire-pressure-pa"
                                                              : key == "--ambient"         ? "--ambient-k"
                                                                                           : key;
        if (!physicalFields.insert(canonical).second ||
            (key == "--ambient" && !physicalFields.insert("--road-temperature-k").second))
            throw std::invalid_argument("Duplicate paired physical input or alias " + key);
        if (key == "--output" || key == "--replay" || key.starts_with("--report-") || key == "--perf-report" ||
            key.starts_with("--cycle-") || key == "--road-load" || key == "--mass" || key == "--dynamic-config" ||
            key == "--stop-after-steps" || key == "--aeromap" || key == "--aero-policy" || key == "--ride-height-m" ||
            key == "--drag-area-m2" || key == "--help")
            throw std::invalid_argument("Paired mode forbids " + key);
        if (++i >= argc || !*argv[i] || (argv[i][0] == static_cast<Character>('-') && argv[i][1] == static_cast<Character>('-')))
            throw std::invalid_argument("Missing paired value for " + key);
        if (key == "--compare-dir")
            directory = std::filesystem::path(argv[i]);
        else if (key == "--cda-a-m2")
            request.dragAreaAM2 = cycleNumber(asciiArgument(argv[i]), key);
        else if (key == "--cda-b-m2")
            request.dragAreaBM2 = cycleNumber(asciiArgument(argv[i]), key);
        else if (key == "--body-a")
            request.bodyA = asciiArgument(argv[i]);
        else if (key == "--body-b")
            request.bodyB = asciiArgument(argv[i]);
        else
            common.emplace_back(key, asciiArgument(argv[i]));
    }
    if (directory.empty() || !seen.contains("--model") || !seen.contains("--cda-a-m2") || !seen.contains("--cda-b-m2"))
        throw std::invalid_argument("Paired run requires --compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B");
    request.common = vehicle::app::parseOptions(common);
    vehicle::app::PairedExperiment pair(std::move(request));
    pair.start();
    while (pair.frame().status == vehicle::RunStatus::Running)
        pair.advance();
    if (pair.frame().status != vehicle::RunStatus::Completed)
        throw std::runtime_error(pair.frame().diagnostic);
    vehicle::app::exportPairBundle(pair, directory, "cli");
    std::cout << "Completed paired accepted-journal bundle; scientific_validation=unvalidated; t=" << pair.frame().a.timeS << " s\n";
    return 0;
}

template <class Character>
int runExperimentReport(int argc, Character** argv) {
    vehicle::app::ExperimentReportRequest request;
    bool haveA = false, haveB = false, haveOutput = false;
    for (int i = 1; i < argc; ++i) {
        const auto option = asciiArgument(argv[i]);
        if (option != "--report-a" && option != "--report-b" && option != "--report-html")
            throw std::invalid_argument("Report mode forbids option " + option);
        if (++i >= argc || !*argv[i] ||
            (argv[i][0] == static_cast<Character>('-') && argv[i][1] == static_cast<Character>('-')))
            throw std::invalid_argument("Missing report value for " + option + "; prefix dash-prefixed filenames with ./");
        const std::filesystem::path path(argv[i]);
        if (option == "--report-a") {
            if (haveA)
                throw std::invalid_argument("Duplicate --report-a");
            haveA = true;
            request.manifestA = path;
        } else if (option == "--report-b") {
            if (haveB)
                throw std::invalid_argument("Duplicate --report-b");
            haveB = true;
            request.manifestB = path;
        } else {
            if (haveOutput)
                throw std::invalid_argument("Duplicate --report-html");
            haveOutput = true;
            request.outputHtml = path;
        }
    }
    if (!haveA || !haveOutput)
        throw std::invalid_argument("Report requires --report-a manifest [--report-b manifest] --report-html new.html");
    vehicle::app::writeExperimentReport(request);
    std::cout << "Offline record report written; integrity/display only; no recomputation or scientific validation performed.\n";
    return 0;
}

void printUsage() {
    std::cout << "vehicle_cli --output file.csv [--powertrain electric|combustion] "
                 "[--model legacy|extended] [--duration seconds] [--throttle 0..1] [--brake 0..1] "
                 "[--initial-speed m/s] [--wind m/s] [--road-grade rise/run (-0.30..0.30)] [--ambient degC] [--payload kg] "
                 "[--altitude m] [--accessory W] [--tire-pressure kPa] [--road dry|wet|snow|ice] "
                 "[--steer deg] [--crosswind m/s] (extended lateral layer, assumed) "
                 "[--aeromap path --aero-policy scientific|exploratory --ride-height-m m] (extended only) "
                 "[--mass-kg kg] [--initial-engine-temperature-k K] [--initial-tire-temperature-k K] "
                 "[--ambient-k K] [--road-temperature-k K] [--tire-pressure-pa Pa] [--steer-rad rad] "
                 "[--step-s seconds] [--stop-after-steps N] "
                 "[--perf-report file.json]\n"
                 "  writes <output>.manifest.json next to the CSV\n"
                 "vehicle_cli --replay file.csv.manifest.json  (recompute and compare, max normalized "
                 "difference <= 1e-6)\n"
                 "vehicle_cli --cycle-energy cycle.txt --road-load A,B,C --mass kg\n"
                 "vehicle_cli --model dynamic --dynamic-config synthetic.json --output new.csv\n"
                 "vehicle_cli --model prototype --prototype-config prototype.json --output new.csv\n"
                 "  prototype.json may add battery, thermal and jointSolver; batteryTemperatureK is the fixed\n"
                 "  battery temperature only when battery is present and thermal is absent. Mechanical-only\n"
                 "  configs keep the guided mechanical integrator. Units, source and initial time are required\n"
                 "  on battery/thermal objects. scientific_acceptance=EXCLUDED\n"
                 "vehicle_cli --report-a A.csv.manifest.json [--report-b B.csv.manifest.json] --report-html new.html\n"
                 "vehicle_cli --prototype-report study.manifest.json --report-output new.html\n"
                 "vehicle_cli --prototype-bundle study.manifest.json --output-dir NEW_DIR\n"
                 "vehicle_cli --compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B [--duration seconds] [--body-a coupe|fastback|track] [--body-b coupe|fastback|track]\n"
                 "  offline record display only; no recomputation or scientific validation; manifest1/2 only\n"
                 "  wheel-end energy, SI coefficients; no efficiency/regeneration/5-cycle adjustment;\n"
                 "  scientific_validation=unvalidated; cannot combine with simulation/replay options\n";
}

int runCycle(const std::filesystem::path& cycleFile, const std::string& roadLoad, double mass) {
    const auto load = cycleRoadLoad(roadLoad, mass);
    if (load.equivalentMassKg <= 0)
        throw std::invalid_argument("--mass must be positive");
    const auto imported = vehicle::cycle::importCycle(cycleFile);
    const auto energy = vehicle::cycle::tractiveEnergy(imported.trace, load);
    std::cout << std::setprecision(17) << "cycle_sha256=" << imported.fileSha256
              << "\nduration_s=" << energy.durationS << "\ndistance_m=" << energy.distanceM
              << "\npositive_J=" << energy.positiveJ << "\nnegative_J=" << energy.negativeJ
              << "\npositive_J_per_m=" << energy.positiveJPerM << "\nscientific_validation=unvalidated\n";
    return 0;
}

int replayRecording(const std::filesystem::path& replayManifest) {
    if (const auto exitCode = vehicle::cli::tryReplayPrototype(replayManifest))
        return *exitCode;
    const auto result = vehicle::app::replay(replayManifest);
    std::cout << "Replay: hash_matches=" << result.hashMatches
              << " structure_matches=" << result.structureMatches << " rows=" << result.rows
              << " max_normalized_difference=" << result.maxNormalizedDifference
              << (result.worstColumn.empty() ? "" : " (" + result.worstColumn + ")")
              << " tolerance=" << vehicle::app::replayTolerance
              << (result.passed ? " -> REPRODUCED" : " -> MISMATCH")
              << " (reproducibility only; scientific validation: UNVALIDATED)\n";
    return result.passed ? 0 : 1;
}

int runLongitudinal(const vehicle::app::Options& options, const std::filesystem::path& output,
                    const std::filesystem::path& perfReport) {
    const auto request = vehicle::app::parseOptions(options);
    if (output.empty())
        throw std::invalid_argument("--output is required");
    const auto wallStart = std::chrono::steady_clock::now();
    if (request.aeromap && request.aeromap->policy == "exploratory")
        std::cerr << "WARNING: explicit exploratory AeroMap " << request.aeromap->path
                  << "; provenance=" << request.aeromap->provenance
                  << "; clamping recorded, scientific_validation=unvalidated\n";
    const auto summary = vehicle::app::runToCsv(request, output);
    const double wallS = std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();
    auto manifest = vehicle::app::describe(request, "cli");
    manifest.replayable = true;
    manifest.replayNote = "deterministic headless run from frozen options";
    vehicle::app::attachCsv(manifest, output);
    vehicle::app::writeManifest(manifest, vehicle::app::manifestPathFor(output));
    if (!perfReport.empty()) {
        // ACCEPTANCE section 3: simulated time / wall time over the whole
        // run loop, including per-step CSV recording (conservative).
        std::ofstream report;
        report.exceptions(std::ios::failbit | std::ios::badbit);
        report.open(perfReport, std::ios::out | std::ios::trunc);
        report << std::setprecision(17) << "{\n  \"model\": \"" << manifest.model << "\",\n  \"step_s\": "
               << summary.stepS << ",\n  \"accepted_steps\": " << summary.acceptedSteps
               << ",\n  \"simulated_time_s\": " << summary.simulatedTimeS << ",\n  \"wall_time_s\": " << wallS
               << ",\n  \"realtime_ratio\": " << summary.simulatedTimeS / wallS
               << ",\n  \"timed_scope\": \"run loop incl. per-step CSV write; excludes manifest hashing\"\n}\n";
        report.close();
    }
    const auto utf8 = output.u8string();
    std::cout << (manifest.executionStatus == "completed" ? "Completed " : "Recorded prefix of ")
              << manifest.model << " model (scientific validation: UNVALIDATED); t="
              << summary.simulatedTimeS << " s, speed=" << summary.finalSpeedMps
              << " m/s; output=" << std::string(utf8.begin(), utf8.end()) << " (+ .manifest.json)\n";
    return 0;
}

template <class Character>
int runGeneral(int argc, Character** argv) {
    vehicle::app::Options options;
    std::filesystem::path output, replayManifest, perfReport, cycleFile;
    bool cycleMode = false, simulationOptions = false;
    std::optional<std::string> roadLoad;
    std::optional<double> mass;
    for (int i = 1; i < argc; ++i) {
        const std::string option = asciiArgument(argv[i]);
        if (option == "--help") {
            printUsage();
            return 0;
        }
        if (++i >= argc)
            throw std::invalid_argument("Missing value for " + option);
        if (option == "--cycle-energy") {
            if (cycleMode)
                throw std::invalid_argument("Duplicate --cycle-energy");
            cycleMode = true;
            cycleFile = std::filesystem::path(argv[i]);
        } else if (option == "--road-load") {
            if (roadLoad)
                throw std::invalid_argument("Duplicate --road-load");
            roadLoad = asciiArgument(argv[i]);
        } else if (option == "--mass") {
            if (mass)
                throw std::invalid_argument("Duplicate --mass");
            mass = cycleNumber(asciiArgument(argv[i]), "--mass");
        } else {
            simulationOptions = true;
            if (option == "--output")
                output = std::filesystem::path(argv[i]);
            else if (option == "--replay")
                replayManifest = std::filesystem::path(argv[i]);
            else if (option == "--perf-report")
                perfReport = std::filesystem::path(argv[i]);
            else if (option == "--aeromap") {
                const auto path = std::filesystem::path(argv[i]).u8string();
                options.emplace_back(option, std::string(path.begin(), path.end()));
            } else
                options.emplace_back(option, asciiArgument(argv[i]));
        }
    }
    if (cycleMode || roadLoad || mass) {
        if (simulationOptions)
            throw std::invalid_argument("--cycle-energy is mutually exclusive with simulation/replay options");
        if (!cycleMode || cycleFile.empty() || !roadLoad || !mass)
            throw std::invalid_argument("--cycle-energy requires a file, --road-load A,B,C and --mass kg");
        return runCycle(cycleFile, *roadLoad, *mass);
    }
    if (!replayManifest.empty()) {
        if (!output.empty() || !perfReport.empty() || !options.empty())
            throw std::invalid_argument("--replay takes no other options; the manifest is the frozen input");
        return replayRecording(replayManifest);
    }
    return runLongitudinal(options, output, perfReport);
}

template <class Character>
int run(int argc, Character** argv) {
    bool reportMode = false;
    try {
        // Scan the entire native argument sequence before help or any old
        // option parser can discard a conflicting new production intent.
        bool dynamicIntent = false, prototypeIntent = false, replayIntent = false,
             reportIntent = false, pairedIntent = false, studyIntent = false,
             prototypeReportIntent = false, prototypeBundleIntent = false;
        for (int i = 1; i < argc; ++i) {
            dynamicIntent |= isToken(argv[i], "--dynamic-config") ||
                             (isToken(argv[i], "--model") && i + 1 < argc && isToken(argv[i + 1], "dynamic"));
            prototypeIntent |= isToken(argv[i], "--prototype-config") ||
                               (isToken(argv[i], "--model") && i + 1 < argc &&
                                isToken(argv[i + 1], "prototype"));
            replayIntent |= isToken(argv[i], "--replay");
            studyIntent |= isToken(argv[i], "--prototype-study");
            prototypeReportIntent |= isToken(argv[i], "--prototype-report");
            prototypeBundleIntent |= isToken(argv[i], "--prototype-bundle");
            reportIntent |= isToken(argv[i], "--report-a") || isToken(argv[i], "--report-b") || isToken(argv[i], "--report-html");
            pairedIntent |= isToken(argv[i], "--compare-dir") || isToken(argv[i], "--cda-a-m2") || isToken(argv[i], "--cda-b-m2") ||
                            isToken(argv[i], "--body-a") || isToken(argv[i], "--body-b");
        }
        if (prototypeReportIntent || prototypeBundleIntent) {
            reportMode = true;
            if (prototypeReportIntent && prototypeBundleIntent)
                throw std::invalid_argument(
                    "--prototype-report and --prototype-bundle are mutually exclusive");
            return runPrototypeFiles(argc, argv, prototypeReportIntent ? PrototypeFiles::Report : PrototypeFiles::Bundle);
        }
        if (studyIntent)
            return runPrototypeFiles(argc, argv, PrototypeFiles::Study);
        if (prototypeIntent)
            return runConfigured(argc, argv, ConfiguredModel::Prototype);
        if (pairedIntent)
            return runPaired(argc, argv);
        if (reportIntent) {
            reportMode = true;
            return runExperimentReport(argc, argv);
        }
        if (dynamicIntent)
            return runConfigured(argc, argv, ConfiguredModel::Dynamic);
        if (replayIntent) {
            if (argc != 3 || !isToken(argv[1], "--replay") || !*argv[2])
                throw std::invalid_argument("--replay requires exactly one manifest and no other options");
        }
        return runGeneral(argc, argv);
    } catch (const vehicle::app::DynamicReplayError& error) {
        std::cerr << "Dynamic replay MISMATCH: " << error.what() << '\n';
        return 1;
    } catch (const std::invalid_argument& error) {
        std::cerr << "Configuration error: " << error.what() << '\n';
        return 2;
    } catch (const std::exception& error) {
        std::cerr << (reportMode ? "Offline report failed; no new complete report published: " : "Experiment failed; output may be incomplete: ") << error.what() << '\n';
        return 3;
    }
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    return run(argc, argv);
}
#else
int main(int argc, char** argv) {
    return run(argc, argv);
}
#endif
