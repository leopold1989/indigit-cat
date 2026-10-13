#pragma once

#include "aero_import.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/manifest.hpp"
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>

namespace aerotest {
namespace fs = std::filesystem;
inline void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}
inline void near(double value, double expected, double tolerance = 1e-10, double scale = 1) {
    // Frozen force scale 1 N, moment scale 1 Nm; dimensioned tests state other scales.
    require(std::isfinite(value) && std::abs(value - expected) / std::max(std::abs(expected), scale) <= tolerance,
            "normalized mismatch: " + std::to_string(value) + " vs " + std::to_string(expected));
}
template <class Error, class Function>
std::string rejects(Function function) {
    try {
        function();
    } catch (const Error& e) {
        return e.what();
    }
    throw std::runtime_error("expected explicit exception");
}
inline std::string read(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    require(static_cast<bool>(in), "read " + path.string());
    std::string bytes{std::istreambuf_iterator<char>(in), {}};
    require(!in.bad(), "read failed");
    return bytes;
}
inline void write(const fs::path& path, const std::string& bytes) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(path, std::ios::binary | std::ios::trunc);
    out << bytes;
    out.close();
}
inline fs::path scratch(const std::string& name) {
    const auto path = fs::temp_directory_path() / ("vehicle-aeromap-" + name);
    fs::remove_all(path);
    fs::create_directories(path);
    return path;
}
inline std::string utf8(const fs::path& path) {
    const auto u = path.u8string();
    return {u.begin(), u.end()};
}
inline vehicle::ExtendedConfig config() {
    auto c = vehicle::assumedExtendedDemo();
    c.base.initialSpeedMps = 20;
    c.base.durationS = 0.01;
    c.mappedAero = vehicle::MappedAeroConfig{vehicle::aero::importAeroMap(VEHICLE_PLANAR_MAP),
                                             vehicle::aero::LookupPolicy::Exploratory, 0.15};
    return c;
}
inline vehicle::app::Options options(const fs::path& map) {
    return {{"--model", "extended"}, {"--aeromap", utf8(map)}, {"--aero-policy", "exploratory"}, {"--ride-height-m", "0.15"}, {"--duration", "0.01"}, {"--initial-speed", "20"}, {"--wind", "3"}, {"--crosswind", "2"}, {"--steer", "1"}};
}
inline std::string snapshotBytes(const vehicle::ExtendedConfig& c, const vehicle::ExtendedSnapshot& s) {
    const auto path = scratch("atomic-snapshot") / "snapshot.csv";
    vehicle::storage::ExtendedCsvWriter writer(path, c);
    writer.write(s);
    writer.close();
    return read(path);
}
} // namespace aerotest
