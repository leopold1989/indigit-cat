#include "vehicle/manifest.hpp"
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>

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
        vehicle::app::Options options;
        std::filesystem::path output, replayManifest, perfReport;
        for (int i = 1; i < argc; ++i) {
            const std::string option = asciiArgument(argv[i]);
            if (option == "--help") {
                std::cout << "vehicle_cli --output file.csv [--powertrain electric|combustion] "
                             "[--model legacy|extended] [--duration seconds] [--throttle 0..1] [--brake 0..1] "
                             "[--initial-speed m/s] [--wind m/s] [--ambient degC] [--payload kg] "
                             "[--altitude m] [--accessory W] [--tire-pressure kPa] [--road dry|wet|snow|ice] "
                             "[--steer deg] [--crosswind m/s] (extended lateral layer, assumed) "
                             "[--perf-report file.json]\n"
                             "  writes <output>.manifest.json next to the CSV\n"
                             "vehicle_cli --replay file.csv.manifest.json  (recompute and compare, max normalized "
                             "difference <= 1e-6)\n";
                return 0;
            }
            if (++i >= argc)
                throw std::invalid_argument("Missing value for " + option);
            if (option == "--output")
                output = std::filesystem::path(argv[i]);
            else if (option == "--replay")
                replayManifest = std::filesystem::path(argv[i]);
            else if (option == "--perf-report")
                perfReport = std::filesystem::path(argv[i]);
            else
                options.emplace_back(option, asciiArgument(argv[i]));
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
        const auto summary = vehicle::app::runToCsv(request, output);
        const double wallS = std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();
        auto manifest = vehicle::app::describe(request, "cli");
        manifest.options = options;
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
        std::cout << "Completed " << manifest.model << " model (scientific validation: UNVALIDATED); t="
                  << summary.simulatedTimeS << " s, speed=" << summary.finalSpeedMps
                  << " m/s; output=" << std::string(utf8.begin(), utf8.end()) << " (+ .manifest.json)\n";
        return 0;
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
