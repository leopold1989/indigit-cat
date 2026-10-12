#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include <cmath>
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
        vehicle::Config config;
        auto extended = vehicle::assumedExtendedDemo();
        bool extendedModel = false;
        bool extendedOptionsUsed_ = false;
        std::filesystem::path output;
        for (int i = 1; i < argc; ++i) {
            const std::string option = asciiArgument(argv[i]);
            if (option == "--help") {
                std::cout << "vehicle_cli --output file.csv [--powertrain electric|combustion] "
                             "[--model legacy|extended] [--duration seconds] [--throttle 0..1] [--brake 0..1] "
                             "[--initial-speed m/s] [--wind m/s] [--ambient degC] [--payload kg] "
                             "[--altitude m] [--accessory W] [--tire-pressure kPa] [--road dry|wet|snow|ice] "
                             "[--steer deg] [--crosswind m/s] (extended lateral layer, assumed)\n";
                return 0;
            }
            if (++i >= argc)
                throw std::invalid_argument("Missing value for " + option);
            if (option == "--output") {
                output = std::filesystem::path(argv[i]);
                continue;
            }
            const std::string value = asciiArgument(argv[i]);
            if (option == "--model") {
                if (value == "extended")
                    extendedModel = true;
                else if (value == "legacy")
                    extendedModel = false;
                else
                    throw std::invalid_argument("Unknown model: " + value);
                continue;
            }
            if (option == "--road") {
                if (value == "dry")
                    extended.road = vehicle::RoadCondition::Dry;
                else if (value == "wet")
                    extended.road = vehicle::RoadCondition::Wet;
                else if (value == "snow")
                    extended.road = vehicle::RoadCondition::Snow;
                else if (value == "ice")
                    extended.road = vehicle::RoadCondition::Ice;
                else
                    throw std::invalid_argument("Unknown road condition: " + value);
                extendedOptionsUsed_ = true;
                continue;
            }
            if (option == "--powertrain") {
                if (value == "electric")
                    config.powertrain = vehicle::Powertrain::Electric;
                else if (value == "combustion")
                    config.powertrain = vehicle::Powertrain::Combustion;
                else
                    throw std::invalid_argument("Unknown powertrain: " + value);
                continue;
            }
            std::size_t consumed = 0;
            const double number = std::stod(value, &consumed);
            if (consumed != value.size() || !std::isfinite(number))
                throw std::invalid_argument("Invalid number for " + option);
            if (option == "--duration")
                config.durationS = number;
            else if (option == "--throttle")
                config.throttle = number;
            else if (option == "--brake")
                config.brake = number;
            else if (option == "--initial-speed")
                config.initialSpeedMps = number;
            else if (option == "--wind")
                config.windMps = number;
            else if (option == "--ambient") {
                extended.ambientTemperatureK = number + 273.15;
                extended.roadTemperatureK = number + 273.15;
                extendedOptionsUsed_ = true;
            } else if (option == "--payload") {
                extended.payloadKg = number;
                extendedOptionsUsed_ = true;
            } else if (option == "--altitude") {
                extended.altitudeM = number;
                extendedOptionsUsed_ = true;
            } else if (option == "--accessory") {
                extended.accessoryPowerW = number;
                extendedOptionsUsed_ = true;
            } else if (option == "--tire-pressure") {
                extended.tirePressurePa = number * 1000;
                extendedOptionsUsed_ = true;
            } else if (option == "--steer") {
                extended.steerAngleRad = number * 0.017453292519943295;
                extendedOptionsUsed_ = true;
            } else if (option == "--crosswind") {
                extended.crossWindMps = number;
                extendedOptionsUsed_ = true;
            } else
                throw std::invalid_argument("Unknown option: " + option);
        }
        if (output.empty())
            throw std::invalid_argument("--output is required");
        if (extendedOptionsUsed_ && !extendedModel)
            throw std::invalid_argument("Environment/thermal options require --model extended");
        if (extendedModel) {
            if (config.powertrain == vehicle::Powertrain::Electric)
                extended.frontDriveTorqueFraction = 0; // EV stays RWD.
            extended.base = config;
            vehicle::ExtendedExperiment experiment(extended);
            vehicle::storage::ExtendedCsvWriter writer(output, extended);
            writer.write(experiment.snapshot());
            experiment.start();
            while (experiment.snapshot().motion.status != vehicle::RunStatus::Completed) {
                experiment.step();
                writer.write(experiment.snapshot());
            }
            writer.close();
            const auto s = experiment.snapshot();
            std::cout << "Completed extended model (UNVALIDATED); t=" << s.motion.timeS
                      << " s, speed=" << s.motion.speedMps << " m/s; mechanical residual="
                      << s.mechanicalEnergyResidualJ << " J, thermal residual="
                      << s.thermalEnergyResidualJ << " J\n";
            return 0;
        }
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
int wmain(int argc, wchar_t** argv) {
    return run(argc, argv);
}
#else
int main(int argc, char** argv) {
    return run(argc, argv);
}
#endif
