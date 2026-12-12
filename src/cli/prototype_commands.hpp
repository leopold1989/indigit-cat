#pragma once

#include <filesystem>
#include <optional>

namespace vehicle::cli {
void runPrototype(const std::filesystem::path& config, const std::filesystem::path& output);
void runPrototypeStudy(const std::filesystem::path& study, const std::filesystem::path& outputDir);

// A recognized prototype run returns its CLI exit code. Other recordings use app::replay.
std::optional<int> tryReplayPrototype(const std::filesystem::path& manifest);
} // namespace vehicle::cli
