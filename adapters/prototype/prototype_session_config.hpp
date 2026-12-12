#pragma once

#include "strict_json.hpp"
#include "vehicle/prototype_application.hpp"
#include <filesystem>
#include <string>
#include <string_view>

namespace vehicle::prototype_io {
// Keep the exact file bytes for publication, even when a study patches a copy of json.
struct LoadedSessionConfig {
    dynamic_io::Json json;
    std::string configBytes, definitionBytes;
    std::filesystem::path definitionPath;
};

// Resolve relative definitions against the configuration file and check the declared hash.
LoadedSessionConfig loadSessionConfig(const std::filesystem::path& path);

// Replay uses only the embedded definition. This path must never open config.definitionPath.
app::PrototypeSessionDefinition parseSessionConfig(const dynamic_io::Json& config,
                                                   std::string_view definitionBytes);
} // namespace vehicle::prototype_io
