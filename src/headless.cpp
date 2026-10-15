#include "cycle_import.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/dynamic_recording.hpp"
#include <charconv>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <optional>
#include <string>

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
int run(int argc, Character** argv) {
    try {
        // Scan the entire native argument sequence before help or any old
        // option parser can discard a conflicting new production intent.
        const auto is = [](const Character* value, std::string_view token) {
            std::size_t i = 0;
            while (value[i] && i < token.size() && value[i] == static_cast<Character>(token[i]))
                ++i;
            return i == token.size() && !value[i];
        };
        bool dynamicIntent = false, replayIntent = false;
        for (int i = 1; i < argc; ++i) {
            dynamicIntent |= is(argv[i], "--dynamic-config") ||
                             (is(argv[i], "--model") && i + 1 < argc && is(argv[i + 1], "dynamic"));
            replayIntent |= is(argv[i], "--replay");
        }
        if (dynamicIntent) {
            std::filesystem::path config, output;
            bool model = false, haveConfig = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--model" && option != "--dynamic-config" && option != "--output")
                    throw std::invalid_argument("Dynamic intent forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing dynamic value for " + option);
                if (option == "--model") {
                    if (model || !is(argv[i], "dynamic"))
                        throw std::invalid_argument("--model dynamic required exactly once");
                    model = true;
                } else if (option == "--dynamic-config") {
                    if (haveConfig)
                        throw std::invalid_argument("Duplicate --dynamic-config");
                    haveConfig = true;
                    config = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!model || !haveConfig || !haveOutput)
                throw std::invalid_argument("Dynamic run requires --model dynamic --dynamic-config path --output path");
            auto prepared = vehicle::app::prepareDynamic(config);
            const auto summary = vehicle::app::runDynamicToCsv(prepared, output);
            std::cout << "Completed dynamic recording; scientific_validation=unvalidated; t=" << summary.simulatedTimeS << '\n';
            return 0;
        }
        if (replayIntent) {
            if (argc != 3 || !is(argv[1], "--replay") || !*argv[2])
                throw std::invalid_argument("--replay requires exactly one manifest and no other options");
        }
        vehicle::app::Options options;
        std::filesystem::path output, replayManifest, perfReport, cycleFile;
        bool cycleMode = false, simulationOptions = false;
        std::optional<std::string> roadLoad;
        std::optional<double> mass;
        for (int i = 1; i < argc; ++i) {
            const std::string option = asciiArgument(argv[i]);
            if (option == "--help") {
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
                             "  wheel-end energy, SI coefficients; no efficiency/regeneration/5-cycle adjustment;\n"
                             "  scientific_validation=unvalidated; cannot combine with simulation/replay options\n";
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
            const auto load = cycleRoadLoad(*roadLoad, *mass);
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
        if (!replayManifest.empty()) {
            if (!output.empty() || !perfReport.empty() || !options.empty())
                throw std::invalid_argument("--replay takes no other options; the manifest is the frozen input");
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
    } catch (const vehicle::app::DynamicReplayError& error) {
        std::cerr << "Dynamic replay MISMATCH: " << error.what() << '\n';
        return 1;
    } catch (const std::invalid_argument& error) {
        std::cerr << "Configuration error: " << error.what() << '\n';
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "Experiment failed; output may be incomplete: " << error.what() << '\n';
        return 3;
    }
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    return run(argc, argv);
}
#else
int main(int argc, char** argv) {
    return run(argc, argv);
}
#endif
