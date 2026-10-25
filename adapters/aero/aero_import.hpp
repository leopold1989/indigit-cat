#pragma once

// AeroMap text importer (adapter; standard library only, no Qt). Converts a
// declared source frame into the domain body frame (X forward, Y left, Z up).
// Import success is NOT CFD/wind-tunnel validation. See adapters/aero/README.md.

#include "vehicle/aero.hpp"

#include <cstdint>
#include <filesystem>
#include <string_view>

namespace vehicle::aero {

inline constexpr std::string_view requiredUnits =
    "SI;speed=m/s;angle=rad;length=m;area=m2;coefficients=dimensionless";

// FNV-1a 64-bit over raw bytes (identifier, not cryptographic authentication).
std::uint64_t fnv1a64(std::string_view bytes);

// Throws std::invalid_argument on missing units/frame/reference data, unknown
// schema/frame/provenance, incomplete/duplicate grids or malformed numbers;
// std::runtime_error if the file cannot be read.
AeroMap importAeroMap(const std::filesystem::path& path);
// Same parse, with the exact imported bytes for application SHA-256 freezing.
AeroMap importAeroMap(const std::filesystem::path& path, std::string& rawBytes);
AeroMap parseAeroMap(std::string_view text);

// Versioned six-axis map (`aeromap-component-cell-2`) importer. Parses and
// validates the declared lattice/quality/provenance structure; it never
// re-issues admission and never treats mapEligible as trusted.
StageAeroMap importStageAeromap(const std::filesystem::path& path);
StageAeroMap importStageAeromap(const std::filesystem::path& path, std::string& rawBytes);
StageAeroMap parseStageAeromap(std::string_view text);

} // namespace vehicle::aero
