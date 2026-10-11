#include "vehicle/csv_writer.hpp"
#include <cmath>
#include <iostream>
#include <string>

template<class Character>
std::string asciiArgument(const Character* argument) {
    std::string result;
    for (; *argument; ++argument) {
        const auto value = static_cast<unsigned long>(*argument);
        if (value > 127) throw std::invalid_argument("Options and numeric values must be ASCII");
        result.push_back(static_cast<char>(value));
    }
    return result;
}

template<class Character>
int run(int argc, Character** argv) {
    try {
        vehicle::Config config;
        std::filesystem::path output;
        for (int i = 1; i < argc; ++i) {
            const std::string option = asciiArgument(argv[i]);
            if (option == "--help") {
                std::cout << "vehicle_cli --output file.csv [--powertrain electric|combustion] "
                             "[--duration seconds] [--throttle 0..1] [--brake 0..1] [--initial-speed m/s]\n";
                return 0;
            }
            if (++i >= argc) throw std::invalid_argument("Missing value for " + option);
            if (option == "--output") { output = std::filesystem::path(argv[i]); continue; }
            const std::string value = asciiArgument(argv[i]);
            if (option == "--powertrain") {
                if (value == "electric") config.powertrain = vehicle::Powertrain::Electric;
                else if (value == "combustion") config.powertrain = vehicle::Powertrain::Combustion;
                else throw std::invalid_argument("Unknown powertrain: " + value);
                continue;
            }
            std::size_t consumed = 0;
            const double number = std::stod(value, &consumed);
            if (consumed != value.size() || !std::isfinite(number))
                throw std::invalid_argument("Invalid number for " + option);
            if (option == "--duration") config.durationS = number;
            else if (option == "--throttle") config.throttle = number;
            else if (option == "--brake") config.brake = number;
            else if (option == "--initial-speed") config.initialSpeedMps = number;
            else throw std::invalid_argument("Unknown option: " + option);
        }
        if (output.empty()) throw std::invalid_argument("--output is required");
        vehicle::Experiment experiment(config);
        vehicle::storage::CsvWriter writer(output, config);
        writer.write(experiment.snapshot());
        experiment.start();
        while (experiment.snapshot().status != vehicle::RunStatus::Completed) {
            experiment.step();
            writer.write(experiment.snapshot());
        }
        writer.close();
        const auto s = experiment.snapshot();
        const auto utf8 = output.u8string();
        std::cout << "Completed (scientific validation: UNVALIDATED); t=" << s.timeS
                  << " s, speed=" << s.speedMps << " m/s, position=" << s.positionM
                  << " m; output=" << std::string(utf8.begin(), utf8.end()) << '\n';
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
int wmain(int argc, wchar_t** argv) { return run(argc, argv); }
#else
int main(int argc, char** argv) { return run(argc, argv); }
#endif
