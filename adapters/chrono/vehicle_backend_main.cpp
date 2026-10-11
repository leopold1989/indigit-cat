// Headless driver for the Chrono backend check.
// Writes one CSV row per accepted step and prints a summary; returns non-zero
// on failure. Not a scientific validation: evidence for the M0 decision gate
// "Chrono single-vehicle constraints/tires, Windows build".
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>

#include "chrono/ChVersion.h"
#include "vehicle_backend.hpp"

namespace {

struct Options {
    double durationS = 5.0;
    double stepS = 1e-3;
    std::string output = "chrono_check.csv";
    vehicle_adapter::DriverSchedule schedule;
};

Options parseOptions(int argc, char** argv) {
    Options options;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto next = [&](double fallback) {
            if (i + 1 >= argc)
                return fallback;
            return std::atof(argv[++i]);
        };
        if (arg == "--duration")
            options.durationS = next(options.durationS);
        else if (arg == "--step")
            options.stepS = next(options.stepS);
        else if (arg == "--output" && i + 1 < argc)
            options.output = argv[++i];
        else if (arg == "--throttle")
            options.schedule.throttleFull = next(options.schedule.throttleFull);
        else if (arg == "--throttle-at")
            options.schedule.throttleRampStartS = next(options.schedule.throttleRampStartS);
        else if (arg == "--brake-at")
            options.schedule.brakeStartS = next(options.schedule.brakeStartS);
        else if (arg == "--brake")
            options.schedule.brakeFull = next(options.schedule.brakeFull);
        else if (arg == "--steer-at")
            options.schedule.steerStartS = next(options.schedule.steerStartS);
        else if (arg == "--steer")
            options.schedule.steerFull = next(options.schedule.steerFull);
        else {
            std::cerr << "Unknown argument: " << arg << "\n";
            std::exit(2);
        }
    }
    return options;
}

}  // namespace

int main(int argc, char** argv) {
    const Options options = parseOptions(argc, argv);

    try {
        vehicle_adapter::ChronoVehicleBackend backend;
        backend.initialize();

        std::ofstream csv(options.output);
        if (!csv) {
            std::cerr << "Cannot open output file: " << options.output << "\n";
            return 1;
        }
        csv << "# chrono adapter check; model=BMW_E90; tire=TMEASY; terrain=rigid_flat; "
               "units=SI; frame=world_Z_up_X_forward; status=unvalidated\n";
        csv << "time_s,pos_x_m,pos_y_m,speed_mps,accel_mps2,yaw_rad,"
               "omega_fl,omega_fr,omega_rl,omega_rr,fz_fl_N,fz_fr_N,fz_rl_N,fz_rr_N\n";

        const std::size_t totalSteps =
            static_cast<std::size_t>(options.durationS / options.stepS);
        vehicle_adapter::Snapshot snap;
        for (std::size_t i = 0; i < totalSteps; ++i) {
            snap = backend.step(options.stepS, options.schedule);
            csv << std::fixed << std::setprecision(6) << snap.timeS << ','
                << snap.positionXM << ',' << snap.positionYM << ',' << snap.speedMps << ','
                << snap.accelerationMps2 << ',' << snap.yawRad;
            for (const auto& w : snap.wheels)
                csv << ',' << w.axleSpeedRadS;
            for (const auto& w : snap.wheels)
                csv << ',' << w.normalLoadN;
            csv << '\n';
        }

        double totalLoad = 0.0;
        for (const auto& w : snap.wheels)
            totalLoad += w.normalLoadN;

        std::printf("chrono adapter check complete\n");
        std::printf("  chrono version : %s\n", CHRONO_VERSION);
        std::printf("  steps          : %zu\n", backend.stepCount());
        std::printf("  sim time       : %.3f s\n", snap.timeS);
        std::printf("  final speed    : %.3f m/s\n", snap.speedMps);
        std::printf("  final accel    : %.3f m/s^2\n", snap.accelerationMps2);
        std::printf("  final yaw      : %.5f rad\n", snap.yawRad);
        std::printf("  tire normal sum: %.1f N\n", totalLoad);
        std::printf("  csv            : %s\n", options.output.c_str());
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "chrono adapter check FAILED: %s\n", error.what());
        return 1;
    }
}
