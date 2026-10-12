#pragma once

#include "vehicle/cycle.hpp"

#include <filesystem>
#include <string>
#include <string_view>

namespace vehicle::cycle {

struct ImportedCycle {
    SpeedTrace trace;
    std::string fileSha256; // SHA-256 of the original bytes, including line endings.
};

// Leading description/header lines, then two space/tab-separated columns:
// time in seconds, speed in declared mph or km/h (case-insensitive).
// Throws std::invalid_argument with a line number on malformed input.
SpeedTrace parseCycle(std::string_view text);
// Additionally throws std::runtime_error on file open/read failure.
ImportedCycle importCycle(const std::filesystem::path& path);

} // namespace vehicle::cycle
