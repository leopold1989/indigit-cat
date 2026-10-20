#pragma once
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <numbers>
#include <ostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace vehicle_adapter::test {
inline void causalRequire(bool ok, const char* reason) {
    if (!ok)
        throw std::runtime_error(reason);
}
inline void causalNear(double actual, double expected) {
    causalRequire(std::isfinite(actual) && std::abs(actual - expected) / std::max(1.0, std::abs(expected)) <= 1e-10,
                  "causal arithmetic/prefix alignment exceeds frozen 1e-10 SI scale");
}
inline double wrapPlaneDifference(double value) {
    if (value >= std::numbers::pi / 2)
        value -= std::numbers::pi;
    if (value < -std::numbers::pi / 2)
        value += std::numbers::pi;
    return value;
}
using CausalRow = std::array<double, 48>;
struct CausalRun {
    std::vector<CausalRow> rows;
    std::vector<std::string> metadata;
    std::string header;
    double steeringMetadata = std::numeric_limits<double>::quiet_NaN();
};
inline CausalRun readCausalCsv(const std::filesystem::path& path) {
    std::ifstream input(path);
    causalRequire(input.is_open(), "causal CSV open failed");
    CausalRun result;
    std::string line;
    while (std::getline(input, line)) {
        if (line.starts_with('#')) {
            const auto key = line.find("steering_normalized=");
            if (key != std::string::npos) {
                const auto end = line.find(';', key);
                causalRequire(end != std::string::npos, "steering metadata malformed");
                const auto begin = key + std::string_view("steering_normalized=").size();
                const auto parsed = std::from_chars(line.data() + begin, line.data() + end, result.steeringMetadata);
                causalRequire(parsed.ec == std::errc{} && parsed.ptr == line.data() + end && std::isfinite(result.steeringMetadata), "invalid steering metadata");
                line.replace(key, end - key, "steering_normalized=PAIRED_VARIABLE");
            }
            result.metadata.push_back(line);
            continue;
        }
        if (result.header.empty()) {
            result.header = line;
            causalRequire(std::count(line.begin(), line.end(), ',') == 47, "causal exact 48 column header");
            continue;
        }
        CausalRow row{};
        std::istringstream cells(line);
        std::string cell;
        std::size_t column = 0;
        while (std::getline(cells, cell, ',')) {
            causalRequire(column < row.size(), "causal extra CSV column");
            if (column == 18 && result.rows.empty()) {
                causalRequire(cell.empty(), "causal first derivative must be missing");
            } else {
                const auto converted = std::from_chars(cell.data(), cell.data() + cell.size(), row[column]);
                causalRequire(converted.ec == std::errc{} && converted.ptr == cell.data() + cell.size() && std::isfinite(row[column]), "causal non-finite/missing CSV value");
            }
            ++column;
        }
        causalRequire(column == row.size(), "causal missing CSV column");
        const double previousTime = result.rows.empty() ? 0 : result.rows.back()[2];
        const double target = previousTime + 0.001;
        const double timeTolerance = 64 * std::numeric_limits<double>::epsilon() * std::max(1.0, std::abs(target));
        causalRequire(row[1] == static_cast<double>(result.rows.size() + 1) && row[2] > previousTime && std::abs(row[2] - target) <= timeTolerance,
                      "causal accepted step/time not aligned to frozen 0.001 s");
        causalRequire(row[20] == previousTime && row[24] == row[20] && row[25] == row[2], "causal input/force time tags");
        causalRequire(row[19] == (result.rows.empty() ? 0 : 1), "causal derivative availability");
        const double w = row[14], x = row[15], y = row[16], z = row[17];
        causalNear(std::hypot(std::hypot(w, x), std::hypot(y, z)), 1);
        causalNear(row[9], (1 - 2 * (y * y + z * z)) * row[6] + 2 * (x * y + w * z) * row[7] + 2 * (x * z - w * y) * row[8]);
        causalNear(row[10], 2 * (x * y - w * z) * row[6] + (1 - 2 * (x * x + z * z)) * row[7] + 2 * (y * z + w * x) * row[8]);
        causalNear(row[11], 2 * (x * z + w * y) * row[6] + 2 * (y * z - w * x) * row[7] + (1 - 2 * (x * x + y * y)) * row[8]);
        for (std::size_t wheel = 34; wheel < 36; ++wheel)
            causalRequire(row[wheel] >= -std::numbers::pi / 2 && row[wheel] < std::numbers::pi / 2, "causal angle outside half-open range");
        result.rows.push_back(row);
    }
    causalRequire(input.eof() && result.rows.size() == 6000, "causal run must have exactly 6000 complete accepted rows");
    return result;
}
inline void validatePairedAngles(const std::array<CausalRun, 3>& runs, std::ostream& report) {
    constexpr std::array<double, 3> requests{0, 0.05, -0.05};
    constexpr std::array<const char*, 3> names{"zero-control", "plus", "minus"};
    const double halfPi = std::numbers::pi / 2;
    std::array<std::array<double, 2>, 3> minimum{}, maximum{};
    for (auto& bounds : minimum)
        bounds.fill(std::numeric_limits<double>::infinity());
    for (auto& bounds : maximum)
        bounds.fill(-std::numeric_limits<double>::infinity());
    for (const auto& run : runs)
        causalRequire(run.rows.size() == 6000 && run.header == runs[0].header && run.metadata == runs[0].metadata,
                      "causal candidate/configuration/metadata identity mismatch");
    for (std::size_t i = 0; i < runs.size(); ++i)
        causalNear(runs[i].steeringMetadata, requests[i]);
    bool branchJump = false, ambiguity = false;
    std::size_t prefixRows = 0, firstEventStep = 0;
    std::array<std::array<double, 2>, 2> previousDelta{};
    for (std::size_t step = 0; step < 6000; ++step) {
        const auto& zero = runs[0].rows[step];
        const bool beforeEvent = zero[20] < 3;
        if (beforeEvent)
            ++prefixRows;
        else if (firstEventStep == 0)
            firstEventStep = step + 1;
        for (std::size_t run = 0; run < runs.size(); ++run) {
            const auto& row = runs[run].rows[step];
            causalRequire(row[0] == zero[0] && row[1] == zero[1] && row[2] == zero[2] && row[20] == zero[20] && row[24] == zero[24] && row[25] == zero[25], "causal accepted-step/time alignment");
            causalNear(row[21], zero[21]);
            causalNear(row[22], zero[22]);
            causalNear(row[23], beforeEvent ? 0 : requests[run]);
            if (beforeEvent) {
                for (std::size_t channel = 3; channel <= 19; ++channel)
                    causalNear(row[channel], zero[channel]);
                for (std::size_t wheel = 34; wheel < 36; ++wheel)
                    causalNear(row[wheel], zero[wheel]);
            }
            if (row[2] >= 3) {
                for (std::size_t wheel = 0; wheel < 2; ++wheel) {
                    minimum[run][wheel] = std::min(minimum[run][wheel], row[34 + wheel]);
                    maximum[run][wheel] = std::max(maximum[run][wheel], row[34 + wheel]);
                    if (step > 0 && std::abs(row[34 + wheel] - runs[run].rows[step - 1][34 + wheel]) >= halfPi - 1e-10)
                        branchJump = true;
                }
            }
        }
        if (!beforeEvent)
            for (std::size_t run = 1; run < runs.size(); ++run)
                for (std::size_t wheel = 0; wheel < 2; ++wheel) {
                    const double rawDifference = runs[run].rows[step][34 + wheel] - zero[34 + wheel];
                    const double delta = wrapPlaneDifference(rawDifference);
                    if (std::abs(std::abs(delta) - halfPi) <= 1e-10)
                        ambiguity = true;
                    if (std::abs(delta - previousDelta[run - 1][wheel]) >= halfPi - 1e-10)
                        branchJump = true;
                    previousDelta[run - 1][wheel] = delta;
                }
    }
    report << std::setprecision(std::numeric_limits<double>::max_digits10)
           << "criterion=DES020_section12; endpoint_accepted_step=6000; endpoint_time_s=" << runs[0].rows.back()[2]
           << "; prefix_rows=" << prefixRows << "; prefix_alignment=PASS; first_event_accepted_step=" << firstEventStep;
    causalRequire(firstEventStep > 1, "causal event boundary absent");
    report << "; first_event_input_eval_time_s=" << runs[0].rows[firstEventStep - 1][20]
           << "; first_event_time_s=" << runs[0].rows[firstEventStep - 1][2]
           << "; requested_event_time_s=3; branch_jump=" << branchJump << "; ambiguity=" << ambiguity << '\n';
    for (std::size_t run = 0; run < runs.size(); ++run)
        for (std::size_t wheel = 0; wheel < 2; ++wheel)
            report << names[run] << " wheel=" << (wheel == 0 ? "FL" : "FR")
                   << " raw_endpoint_rad=" << runs[run].rows.back()[34 + wheel]
                   << " time_3_to_6_min_rad=" << minimum[run][wheel] << " time_3_to_6_max_rad=" << maximum[run][wheel] << '\n';
    bool directionPass = true;
    for (std::size_t wheel = 0; wheel < 2; ++wheel) {
        const double plus = wrapPlaneDifference(runs[1].rows.back()[34 + wheel] - runs[0].rows.back()[34 + wheel]);
        const double minus = wrapPlaneDifference(runs[2].rows.back()[34 + wheel] - runs[0].rows.back()[34 + wheel]);
        report << "wheel=" << (wheel == 0 ? "FL" : "FR") << " delta_plus_rad=" << plus << " delta_minus_rad=" << minus << '\n';
        directionPass = directionPass && plus > 1e-10 && minus < -1e-10;
    }
    causalRequire(!branchJump && !ambiguity, "causal branch jump/half-turn ambiguity; endpoint direction not proven");
    causalRequire(directionPass, "causal fixed-endpoint per-wheel direction not proven above 1e-10 rad");
    report << "paired_causal_direction=PASS_SOFTWARE_ONLY\n";
}
inline void validateHalfSteering(const CausalRun& run, std::ostream& report) {
    causalNear(run.steeringMetadata, 0.5);
    const auto& last = run.rows.back();
    causalRequire(last[1] == 6000 && std::abs(last[23] - 0.5) <= 1e-10, "original half steering endpoint/request");
    for (std::size_t wheel = 34; wheel < 36; ++wheel)
        causalRequire(std::abs(last[wheel]) > 1e-10 && std::abs(last[wheel] - 0.5) > 1e-10, "actual wheel observation is zero or numeric request copy");
    causalRequire(std::abs(last[9] - last[6]) > 1e-10 * std::max(1.0, std::abs(last[6])), "half steering body/world longitudinal velocity indistinguishable");
    report << std::setprecision(17) << "original_half_step=6000; raw_fl_rad=" << last[34] << "; raw_fr_rad=" << last[35]
           << "; vel_body_x_mps=" << last[9] << "; vel_world_x_mps=" << last[6] << "; body_inverse_rotation=PASS\n";
}
} // namespace vehicle_adapter::test
